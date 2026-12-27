# Plan: load the annual reports of the trustees in SILO-BZ

Status on 2026-12-27: **stopped at step 1. Nothing is built in SILO-BZ.** The owner starts each step. The entry in the SILO-BZ register is `docs/planning/OPEN_ITEMS.md`, item 30.

## What it gives

Each debenture has a trustee (agente fiduciário) that files 1 report a year with CVM. Many reports print the covenant limit, the measured level of each quarter, the rating and the asset code. No open table has the measured level. It is the distance between a company and a breach, which is the number that the stress test of this repository does not have.

SILO-BZ already has the link of each report in `cia_event`, and nobody reads the content.

| Year of filing | 2018 | 2019 | 2020 | 2021 | 2022 | 2023 | 2024 | 2025 | 2026 |
|---|---|---|---|---|---|---|---|---|---|
| Reports | 1,467 | 1,363 | 636 | 763 | 896 | 1,108 | 1,095 | 1,302 | 1,245 |
| Companies | 268 | 261 | 230 | 266 | 310 | 342 | 360 | 366 | 369 |

Counted in the SILO-BZ database on 2026-12-27. All have a link.

## What is proven here, and what is not

- **Proven for 1 trustee.** On 24 reports that the author of the code did not see, 178 of 178 facts are right and 178 of 211 are found. Pentágono gives 163 of the 178. For the other trustees the code finds 15 of 46.
- **No paid model.** The readers are plain code in `src/trustee/readers/`.
- **Not proven: other years.** All the reports that we read were filed in one season, about the year 2025.
- **Not proven: the share of the market.** In our 74 reports, 55 are of Pentágono. Our companies are large, so the share in all 1,245 reports of 2026 can be different.
- **Not proven: that it improves the study.** No covenant level is in the model yet.

## Steps

Each step has a test that can stop the plan. Do them in this order.

### 1. Does the CVM document server answer? No

**Done on 2026-12-27. Failed, so the plan stops here.** The owner ran the deed reader of SILO-BZ with the 2 protocols and `dry_run=true` (run 52113383984). For both filings the server sent an HTML page in place of the PDF (HTTP 200), on each of 2 attempts. We do not know what the page says: the downloader does not keep it. Nothing was read or stored. We do not work around it. The text below is the plan as it was written before this run.

The server answers a few requests and then blocks. In 9 attempts here, 4 reports arrived, 2 answers were not a PDF and 3 were refused (HTTP 403). The other 70 of our 74 files came from the sites of the issuers. SILO-BZ has a downloader for this server (`src/fetchers/rad_fetcher.py`), made for the debenture deeds. Its log shows no run of the deed reader in the 120 days before 2026-12-27.

- Do: the owner starts the deed reader that exists, with the 2 protocols of item 28 and `dry_run=true`. It needs no new code. It makes a small paid model call. If both PDFs arrive, start it again with `limit=20`.
- Go on if: all 20 filings arrive with no block. 2 filings alone prove nothing, because the block came after a few.
- **Stop if: the server refuses. Do not work around it.** The other path is the site of each issuer, which is a new and larger plan.

### 2. Does the reader work on the text that SILO-BZ extracts? Yes, with 1 small step

**Done on 2026-12-27. Passed.** This repository extracts text with `pypdfium2` 5.15.2. SILO-BZ uses `pypdf` 7.2.0. We extracted the 74 reports with `pypdf` and ran the same readers, with no change in them.

| Text | Right | Found |
|---|---|---|
| `pypdfium2` (what we have) | 178 of 178 | 178 of 211 |
| `pypdf`, as it comes | 15 of 15 | 15 of 211 |
| `pypdf`, with the spaces cleaned | 178 of 178 | 178 of 211 |

- `pypdf` adds spaces and empty lines, so the readers do not know the cover of Pentágono. They refuse the report and give no wrong fact.
- The cleaning makes each run of spaces 1 space, removes the spaces at the ends of a line and removes empty lines:

```python
def clean(text):
    lines = (re.sub(r"[ \t\xa0]+", " ", line).strip() for line in text.split("\n"))
    return "\n".join(line for line in lines if line)
```

- With it, the 74 reports give the same rows in both texts: 170 instruments, 605 covenant rows and 174 rating rows, with the same pages and quotes. We chose the rule on the 50 development reports and ran it 1 time on the 24 gold reports.
- So SILO-BZ needs no new dependency for the text.
- SILO-BZ must keep the text of each page apart. Its `pdf_text` joins the pages, and the evidence of a fact needs the page number.

### 3. Who is the trustee of each report?

- Do: download 100 reports of 2026, drawn at random, and count them by trustee and by layout.
- Go on if: Pentágono has at least 40 % of them. This limit is a judgement, written before the count.
- The count also says which reader to write next.

### 4. Load 1 year, for Pentágono only

Build it on what the deed reader has: the pending query on `cia_event`, the downloader, the run table and 1 row of `cvm_ingest_log` for each run.

| Table (proposed name) | 1 row is | Key |
|---|---|---|
| `cia_trustee_report_run` | a report that was read, with its status | `protocolo`, `versao`, `reader_version` |
| `cia_trustee_covenant` | a covenant level or a state, for 1 asset and 1 quarter | `protocolo`, `versao`, `reader_version`, `ordinal` |
| `cia_trustee_rating` | a rating claim or a state, for 1 asset | `protocolo`, `versao`, `reader_version`, `ordinal` |

Rules that come with it:

- The issuer is the company of the register, never a CNPJ of the text.
- Each fact has its page and its quote.
- A report with an unknown layout gives a state and no fact. It never gives a guess.
- **Add 1 field that we do not have: is the test still being validated by the trustee?** 21 of our 25 reports with levels say so about December. Without this field, a preliminary number looks final.
- Agency names stay as printed, with 1 more column for the agency. S&P alone has 5 spellings.
- The rating table waits for the decision of the owner on the terms of the agencies. The covenants do not need it.
- The tables are internal. No API in this step.

Accept it if: the readers give the same facts in SILO-BZ as here on the 74 reports, and a person checks 30 random covenant rows of new reports against their pages, with at most 1 wrong.

### 5. More years, then more trustees

- Go back 1 year at a time. Check 20 rows of each year by hand before the next.
- Write the next reader in the order of the count of step 3. Vórtx prints no covenant: its reports send the reader to its site.

## Decisions for the owner

| Decision | Options | Suggestion |
|---|---|---|
| Which comes first: SILO-BZ, or a test in the model here? | SILO-BZ first gives data for all companies. The model first shows whether the data is useful, but with few companies | Step 1 failed and step 2 passed. So test the model with the 50 reports before step 4 |
| May we store grade, agency and date of a rating? | Yes, no, or ask the agencies | Leave the rating table out until the terms are read |
| Does the gold set go to SILO-BZ? | It stays here (the decision of 2026-12-18), or it moves | Keep it here. Run the score here on the output of SILO-BZ |

## Not in this plan

Deeds, minutes of holders, CRI and CRA, OCR, a paid model, and an API resource.
