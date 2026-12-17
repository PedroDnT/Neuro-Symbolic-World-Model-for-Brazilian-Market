# Handoff: quote-checked LLM extraction from CVM filings

This page describes the extraction pipeline of this project in enough detail to port it
to another codebase, such as SILO. It is a description and a proposal, not a decision:
the SILO owner decides whether and how to adopt it.

Code: `src/extraction/` (`sources.py`, `schemas.py`, `llm.py`, `validate.py`,
`pipeline.py`, `aggregate.py`, `corrections.json`).

## 1. What it does

It reads free-text parts of CVM filings that no structured CVM dataset holds, and turns
them into typed facts. Each fact carries a verbatim quote of its source, and a fact is
kept only if a mechanical check finds that quote in the source text.

3 tasks:

| Task | Source document | Output per company |
|---|---|---|
| `debt` | DFP 2024, notes to the statements (PDF) | Each loan, financing or debenture line: indexer, amount, swapped to CDI or not, lender, instrument |
| `suppliers` | FRE 2021, section 7 (activities) | Each named supplier or customer, its role and the stated dependence |
| `fx_sensitivity` (and `_2014`, `_2019`) | DFP notes, IFRS 7 sensitivity table | Each exchange-rate scenario row: rate change, effect on profit, effect on equity |

Why it matters: the structured CVM data give only total debt and a foreign-currency
split. They do not say how much debt pays CDI, IPCA or dollars, whether it is swapped,
or who the lenders are. That information exists only in the PDF notes.

## 2. Pipeline

A LangGraph state graph per (company, task):

```
fetch -> locate -> extract -> validate -> write
                     ^           |
                     +-----------+  1 retry, only when items were dropped
```

1. **fetch** (`sources.document_link`, `sources.fetch`)
   - Reads the yearly CVM index `{doc}_cia_aberta_{year}.zip` from
     `dados.cvm.gov.br/.../DOC/{DFP|FRE}/DADOS/`. It holds `CD_CVM`, `VERSAO`,
     `DT_REFER`, `DT_RECEB`, `ID_DOC` and `LINK_DOC`.
   - Takes the last filed version of the company's document.
   - Point-in-time option: `received_by` keeps only the versions CVM received by a
     date. The deep study used it so the 2014 and 2019 notes are the versions known at the time.
   - Downloads the document zip from `LINK_DOC` (the CVM document server). A response
     that is not a zip raises an error; it is never parsed.
2. **locate** (`sources.locate_*`): keeps only the pages that matter, so the model reads
   a few pages, not a 300-page PDF.
   - DFP: 1 PDF inside the zip; text per page with PDFium, cached as `.pages.json`.
   - FRE: a zip inside a zip (`.fre`); `AnexoDocumento.xml` holds each free-text item as
     a base64 PDF; group `828` is section 7.
   - Debt pages: a page needs a debt word (`empréstimos|financiamentos|debêntures`) and
     at least 2 indexer words (`CDI, IPCA, SELIC, TJLP, TLP, SOFR, LIBOR, pré-fixado,
     indexador, % a.a.`). At most 8 pages, ranked by indexer hits.
   - Sensitivity pages: `sensibilidade` or `cenário provável`, plus a currency word.
     At most 6 pages.
   - Supplier items: keyword hits; a long item keeps only 1,500-character windows around hits.
   - Budget: 60,000 characters per call. Pages go back into document order.
   - No page found: status `no_sections`, no model call, no cost.
3. **extract** (`llm.extract`): 1 structured-output call (section 4).
4. **validate** (`validate.py`): the mechanical check (section 5). Dropped items go back
   to the model once, each with its reason, in the same prompt. Only the last answer
   counts, so a line is never counted twice.
5. **write**: appends the kept facts and 1 run record. A `--redo` run replaces the old
   lines only when the new run ends in a final status, so a failed rerun never deletes
   a paid result.

Run status values: `ok`, `no_document`, `no_sections`, `refused`. A failed pair (timeout,
cut reply) is not marked final, so the next run tries it again.

## 3. Schemas (Pydantic, `schemas.py`)

Every item has `quote`: "1 sentence or table line copied from the text, exactly as
written, at most 300 characters".

- **DebtSlice**: `indexer` (one of `CDI, SELIC, IPCA, TJLP_TLP, USD, EUR, OTHER_FX,
  FIXED, OTHER`; foreign currency wins over the rate type), `amount` (plain number in the
  table's unit), `hedged_to_cdi`, `lender`, `instrument`, `quote`.
  **DebtExtraction** adds `unit` (`BRL`, `BRL_thousand`, `BRL_million`, `not_stated`) and
  `total_debt`.
- **CounterpartyFact**: `counterparty`, `role` (supplier or customer), `description`,
  `dependence` (high, moderate, low, not_stated), `quote`.
- **SensitivityScenario**: `currency`, `scenario` (name as written), `rate_change_pct`,
  `effect_on_profit`, `effect_on_equity` (signed; a loss is negative), `quote`.

The instructions (same file) say: use only the text; 1 item per table line; consolidated
column, most recent date; never a total together with its parts; write `1.234.567` as
`1234567`; return an empty list when the text has nothing.

## 4. Model call and cost control (`llm.py`)

- OpenAI Responses API, `responses.parse` with the Pydantic class as `text_format`.
  Model `gpt-5.1`, reasoning effort `medium`, `max_output_tokens` 32,000 (16,000 cut
  long debt tables), timeout 300 s, `store=False`. All set by environment variables.
- The SDK does not retry. LangGraph retries a node once on a server error, never on a
  4xx.
- **Spending cap** (`EXTRACTION_CAP_USD`, default 25): before each call, its worst-case
  cost (input chars / 2 tokens, plus the full output limit) is reserved under a lock.
  The call is refused if spent + reserved + worst would pass the cap, so parallel
  workers cannot pass it together.
- **Ledger** `data/extraction_cost.json`: real token usage is booked after each call. A
  call that failed after it was sent is booked at its worst case (the provider can bill
  it). A 4xx is booked at 0. The ledger can only overstate.
- A reply cut by the token limit raises `IncompleteReply`; it is a failure, not a refusal.

## 5. The check: why the output can be trusted (`validate.py`)

This is the part worth porting. A fact is **dropped and counted, never corrected**.

1. **The quote must be in the text the model read.** Both sides are normalized:
   Unicode NFKC, case fold, and removal of white space, hyphens, soft hyphens, `U+FFFE`
   (PDFium's line-end hyphen) and the dashes `U+2010` to `U+2015`. PDF text breaks
   lines and words; the check ignores only that, never a different word. A quote under
   20 normalized characters is rejected. The kept fact records the page where it was found.
2. **A debt amount must be 1 number of its own quote, or the sum of 2.** Numbers are
   read in Brazilian format (`1.234.567`, `1.234,5`, `12,5`); a number followed by `%`
   is a rate and is not read. The tolerance is 1e-6 relative: the amount is a copy,
   not an estimate. The sum of 2 covers tables that give only current and non-current.
   Negative amounts are rejected.
3. **A sensitivity effect** must be 1 number of its quote (sign from the item).
4. **A counterparty** must be named inside its own quote.

An earlier tolerance of 0.5 accepted some wrong-scale amounts by chance; the exact check
removed them.

## 6. From facts to a debt profile (`aggregate.py`)

- **Unit.** The model's unit label was wrong for 3 tables (it said `BRL` for tables in
  thousands). So only a stated thousand or million is trusted. Otherwise the factor (x1,
  x1,000, x1,000,000) that puts the line sum closest to the filed debt is used, only if
  the ratio is between 0.5 and 2. Else the unit is `unclear` and the profile is unusable.
- **Filed debt** = accounts 2.01.04 + 2.02.01 of the structured DFP at the note's date.
- **Total check.** A profile is usable when the line sum is within 20 % of the total the
  note states, or of the filed debt, or when the note states no total. Status values:
  `ok`, `ok_filed_total`, `ok_no_stated_total`, `unit_unclear`, `sum_differs_from_total`,
  `no_amounts`.
- **Buckets.** Floating = CDI or SELIC indexer, or any line swapped to CDI. IPCA = IPCA
  and not swapped. FX = foreign currency and not swapped. A `FIXED` or `OTHER` line also
  counts as foreign when its quote names a currency (USD, Dólar, Euro, Iene, US$, SOFR,
  LIBOR, ACC, ACE, "moeda estrangeira"); the word "bond" alone does not.
- **FX cross-check.** Lines that name a foreign currency (swapped or not) are compared
  with the filed split "Em Moeda Estrangeira" (2.01.04.01.02 + 2.02.01.01.02). Between
  0.8 and 1.2 is `ok`; below is `fx_lines_missing`; above is `fx_above_filed`. A filed 0
  means the check cannot run (`no_filed_split`); 49 companies file 0, Petrobras and
  Vale among them. The flag never changes the numbers.
- **Supplier links.** A named party matches a listed company only by exact normalized
  name (accents, punctuation, legal suffix, a leading "Grupo"/"Sistema" removed). No
  fuzzy score: a name that does not match is counted and dropped.

## 7. Reviewed corrections (`corrections.json`)

A person can fix a fact, but only with evidence:

- Each correction quotes its source verbatim (document id and quote). The quote must be
  found in the cached document, or the run stops.
- `set`: changes fields of the facts that match. It must match exactly the number of
  facts in its `expect` field, or the run stops. A correction that no longer applies is
  never skipped silently.
- `add`: adds a debt line the model missed. The line must pass the same check as an
  extracted line, must come from the same filing, and must not already exist.
- Every change is logged to `data/corrections_applied.csv` with old value, new value,
  reason and evidence. Corrected facts carry `corrected_by` and `original`.

Example: CPFL's 3 foreign-currency loans are swapped to CDI (DFP 2024, page 140), so
they move from the dollar bucket to the floating bucket.

## 8. Outputs

| File | Holds |
|---|---|
| `data/extracted_facts.jsonl` | 1 line per kept fact: company, task, fields, quote, page, document (id, version, reference date, received date, link), model |
| `data/extraction_runs.jsonl` | 1 line per (company, task): status, kept, dropped, attempts, cost, characters read, unit and stated total |
| `data/debt_profile.csv` | Per company: shares and amounts in reais by bucket, unit basis, total check status, FX cross-check |
| `data/extracted_edges.csv` | Supplier links between listed companies, with evidence |
| `data/corrections_applied.csv` | The correction log |
| `data/extraction_cost.json` | The cost ledger |

## 9. Measured results

- 202 runs (100 companies x 2 tasks, plus 1 that left the universe): 194 `ok`, 8 with no
  matching section. Cost US$ 21.86 against a US$ 25 cap.
- Usable debt profiles for 83 of 100 companies.
- 12 debt runs re-ran after the amount check moved into the extract step, so the model
  saw why each line was rejected: US$ 1.14; 10 of the 12 became usable.
- 26 profiles match the filed FX split within 20 %; 49 cannot be checked (filed 0); 8 flagged.
- Stated FX sensitivities extracted and reviewed for 46 companies (2024), plus the 2014
  and 2019 notes for the deep study.
- 5 reviewed corrections changed 15 facts.

## 10. Known failure modes

| Failure | Example | Effect |
|---|---|---|
| Notes are images, no text layer | PRIO, Magazine Luiza, Azevedo & Travassos | `no_sections`; needs OCR |
| Text layer is unreadable glyphs | Vulcabras, Positivo | `no_sections` |
| Model's unit label wrong | 3 tables in thousands labelled `BRL` | Fixed by the unit rule (section 6) |
| Model read the wrong total | Direcional (a cash-flow table), Taurus (the 2023 column) | Passed through the filed-debt check |
| Debt outside the note | Petrobras: R$ 230 bn of leases | Lines are correct but miss leases |
| FX line names no currency | Randon, Frasle fixed-rate lines | FX too low; flagged by the cross-check |
| Swap offsets in the table | Minerva: lines counted before a R$ 7.9 bn swap offset | Floating debt slightly too high |
| Lines exceed the filed split | JBS: 13 times its filed FX split | Flagged; the filed split looks incomplete |

## 11. Porting it to SILO: fit with its rules

SILO's rules (`AGENTS.md`, "Data integrity rules") and how this pipeline meets them:

| SILO rule | Today | Change needed |
|---|---|---|
| 1. Never fabricate | Met: a failed check drops the fact | None |
| 2. No silent failures | Met: every pair ends with a status and a run record | Write the run record to `cvm_ingest_log` |
| 3. Provenance | Met: document id, version, received date, page, quote, model | Keep the same fields as columns |
| 4. Validate before upsert | The quote and amount checks are the validator | Call them from the SILO validator path |
| 5. Idempotent upsert | Not met: appends JSONL | A named UNIQUE key and `ON CONFLICT DO UPDATE` |

Proposed shape, not decided:

- A long fact table of debt lines keyed on `(cd_cvm, id_doc, version, page, quote_hash)`,
  with indexer, amount, unit, hedged flag, lender, model and prompt version.
- A run table (or `cvm_ingest_log` rows) with status, counts and cost.
- The debt profile as an analytical view, not a stored table.
- Cron: extract only filings that are new or have a new version (`DT_RECEB` delta), so
  the daily run spends near 0.

Open points for the owner:

1. **Cost in a cron.** A run cost US$ 0.11 on average here (US$ 21.86 for 202 runs). A
   spending cap per run is needed, and an API key secret in GitHub Actions.
2. **The model is not deterministic.** A rerun can give different lines. Store the model
   name and a prompt version, and decide when a rerun replaces old lines.
3. **Images.** 5 of the 100 companies had notes with no readable text (images or
   glyphs). They need OCR, which this pipeline does not have.
4. **Public output.** SILO's rule forbids naming vendors in public-facing output, so the
   model provider stays out of docs and commit messages there.
5. **Process.** SILO's "Discovery is not prioritization" rule applies: this needs a SILO
   issue and the owner's go-ahead before any work starts.
