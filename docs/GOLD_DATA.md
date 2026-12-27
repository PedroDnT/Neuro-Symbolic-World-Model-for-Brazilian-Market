# Gold data: every human-reviewed file in this repository

This is the index of the data that a person (or 2 independent readers and the author)
checked against the source filing. It is the gold set for the next extraction benchmark.
The files stay where the code reads them; this page is the one place that lists them.

Decision (owner, 2026-12-18): the gold data stays in this repository for now. It does not
go to SILO.

## Files

| File | Records | What it holds | How it was reviewed |
|---|---|---|---|
| `src/extraction/fx_sensitivity_reviewed.json` | 46 companies | Stated FX sensitivity from the DFP 2024 notes: scope, rate change, effect on profit and equity, quote, page, confidence, `first_pass_correct` | A reader checked each first-pass extraction against the notes; `note` says what changed. Read by `src/evaluation/freeze_stated_sensitivity.py` |
| `src/extraction/corrections.json` | 5 corrections (15 facts) | Fixes to the debt extraction: CPFL and Sabesp FX loans swapped to CDI, Braskem foreign-currency lines, the Energisa FX debt line, Grendene not dependent on Braskem | Each correction quotes its source verbatim; the code refuses a correction whose quote is not in the document. Read by `src/extraction/aggregate.py` |
| `docs/deep_study/validation_2015_2020/reviews.json` | 63 company-shocks | Stated FX sensitivity in the 2014 and 2019 notes, 2 independent readings each | 2 readers without the event labels; see `docs/DEEP_STUDY.md`, "Review" |
| `docs/deep_study/validation_2015_2020/flags.csv` | 63 rows | Equity, FX loans, debt and the F-S / F-D flags per company-shock | Recomputed from the readings by RE7 |
| `docs/deep_study/validation_2015_2020/event_readings.json` | 2 readers (A, B) | Credit-event readings of CVM notices and statements after the 2015 and 2020 dollar shocks | 2 readers without the flags; the author settled 1 disagreement from the source |
| `docs/deep_study/validation_2015_2020/events.csv` | 63 rows | The settled event list: event or not, first date, categories, FX cited | Settled from the 2 readings |
| `docs/deep_study/backtest_2008/*.json` | 12 files (6 companies x 2 readers) | Equity, FX rate, debt and quotes from documents filed before 2008-09-01 (Aracruz, Braskem, Embraer, Gol, Perdigão, VCP) | 2 readers per company; the author read the source where they disagreed |
| `store/gold/readings/<cd_cvm>/A.json`, `B.json` | 25 companies x 2 readers | Debt lines, maturity buckets and covenants of the DFP 2025 notes, with quote and page | Reader A read the text layer and reader B the page images, without seeing each other. They agree on 98 % of the items. Open cases are in `disagreements.json`; the changes made after the readings are in `CHANGES.md` |
| `store/gold/settled/<cd_cvm>.json`, `set_aside.json`, `picture_facts.json` | 25 companies: 1,121 gold items, 56 set aside, 28 picture facts | The answer key of the extraction benchmark: 731 debt lines, 290 maturity buckets and 100 covenants, each with quote, page and decision | 1,112 items are agreed by the 2 readers and 9 follow a decision of `decisions.json`. `python -m src.benchmark.check_gold store/gold` finds every quote in the text layer and rebuilds the files from the readings |
| `store/gold/omitted/<reader>_<cd_cvm>.json` | 25 companies x 2 readers | What a reader left out on purpose, with the reason | Same readers |
| `store/gold/trustee/readings/{A,B}/`, `settled/` | 24 trustee annual reports: 40 instruments, 139 covenant rows and 40 rating rows | The answer key for the readers of trustee reports; `RULES.md` was committed before any reading | Reader A read the text and reader B the page images. They agree on every scored field. Both are language models, and no person has checked the set. `python -m src.trustee.score store/gold/trustee --min-precision 0.95` scores the code |
| `store/obligations/readings/<id_doc>/A.json`, `B.json` | 12 filings x 2 readers | What 11 companies owe outside the loan note (leases, supplier finance, receivables sold, guarantees and others), with quote and page | 2 independent model readings of the same text layer |
| `store/obligations/settled/<id_doc>.json` | 12 filings: 154 facts and 2 other accepted answers | The answer key of the obligations, with 1 answer for each of 9 fixed questions | 142 facts are in both readings and 14 follow `decisions.json` (the page or the owner). `store/obligations/README.md` lists the limits |
| `store/obligations_new/` | 30 filings of 30 other companies, drawn at random: 255 facts | The same as `store/obligations/`, for an honest rate on new companies | 207 facts are in both readings, and `decisions.json` settles the rest. It holds 38 facts that the check refuses and a page proves |
| `store/obligations_new_2/` | 30 filings of 30 more companies, the next ones of the same draw: 281 facts | The same, for a 2nd honest rate after the instructions and the check were corrected | Both readings gave the same 270 items, and `decisions.json` settles the rest. It holds 6 facts that the check refuses and a page proves |
| `store/obligations_all/readings/` | 10 filings drawn from the 30 largest companies | The control of stage 1 of the scale: how many `agreed` facts of the models are right (61 of 63) | 2 independent AI readers, without the replies of the models. The differences are not settled into a key |

## What is not here

The full debt extraction of 2026-10 (100 companies, about 200 runs, US$ 21.86) lived in
`data/extracted_facts.jsonl`, `data/extraction_runs.jsonl` and `data/debt_profile.csv`.
`data/` is ignored by git, so those files were never committed, and they were lost when the
work container was replaced. The code (`src/extraction/`) rebuilds them. Only the 5
corrections above, which a person reviewed, are kept.

Lesson for the next extraction: write every result to a store that outlives the machine
(a committed file for small gold data, a database for the rest), never only to `data/`.

## Use as a benchmark

- **FX sensitivity:** `fx_sensitivity_reviewed.json` and `reviews.json` are field-level
  answers with quote and page, for 46 + 63 documents.
- **Debt lines:** only the 5 corrections are human-checked. A debt benchmark needs a new
  gold set, or the filed totals (accounts 2.01.04 + 2.02.01 and the FX split) as a weaker check.
- **Credit events:** `events.csv` is a labelled target for 63 company-shocks.
