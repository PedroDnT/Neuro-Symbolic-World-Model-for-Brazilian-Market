# Final facts and warehouse of round 1

Written by `python -m src.evalset.final store/benchmark store/final`. Do not edit these files by hand.

The facts are the text run of the winner of the benchmark, T3 (`meta/muse-ember-1.1`): the run
that was scored, built again from its saved replies. No new call was made, because a new run gives other
answers. `ledger.json` holds the 31 entries of the benchmark ledger that paid these
replies, US$ 0.10587653604. This is not a new spend: do not add it to the cost of the benchmark.

| File | What it is |
| --- | --- |
| `facts/` | the saved replies (`runs/`), and the records that the check accepted, 1 file per table |
| `warehouse.duckdb` | the DuckDB file, built from `facts/` |
| `quality.csv` | for each company and table: how good the data is, and when not to trust it |
| `ledger.json` | what the replies cost |

Rows: company 25, covenant 98, debt_line 532, document 25, extraction_run 25, maturity_bucket 314, page 526.

## Quality: score 0.897, averages of 25 companies

| Table | Precision | Recall | F1 |
| --- | --- | --- | --- |
| debt_line | 0.800 | 0.784 | 0.789 |
| maturity_bucket | 0.926 | 0.972 | 0.943 |
| covenant | 0.960 | 0.960 | 0.960 |

Look at `quality.csv` before you use a company. `records` can be more than `pairs` plus `wrong`: a record on
the set-aside list of the gold is not scored, and a covenant that is printed twice counts once.

Do not trust these tables (F1 at or under 0.5, or no gold):

- AXIA ENERGIA S.A. (2437), debt_line: F1 is 0.286 (wrong records: 5, missing items: 5)
- VALE S.A. (4170), covenant: F1 is 0.500 (wrong records: 1, missing items: 1)
- PETROLEO BRASILEIRO S.A. PETROBRAS (9512), debt_line: F1 is 0.500 (wrong records: 2, missing items: 4)
- CIA SANEAMENTO BASICO EST SAO PAULO (14443), debt_line: F1 is 0.118 (wrong records: 3, missing items: 12)
- ENERGISA S.A. (15253), debt_line: F1 is 0.000 (wrong records: 10, missing items: 210)
- NEOENERGIA S.A. (15539), maturity_bucket: F1 is 0.375 (wrong records: 5, missing items: 5)
- CPFL ENERGIA S.A. (18660), debt_line: the tables of the filing are pictures, so there is no gold and no record
- CPFL ENERGIA S.A. (18660), maturity_bucket: the tables of the filing are pictures, so there is no gold and no record
- J&F S.A. (28142), debt_line: F1 is 0.000 (wrong records: 26, missing items: 25)
- J&F S.A. (28142), covenant: F1 is 0.500 (wrong records: 2, missing items: 2)

## Build again

`python -m src.evalset.check_rebuild store/final` builds everything again and compares the bytes. Use the
DuckDB version of `requirements.txt`: another version can write other bytes.
`src/warehouse` changed after the benchmark (the storage setting only), so its git tree is not the one that
the rule of `docs/BENCHMARK_ROUND1.md` names, and every step of `src.benchmark.run` but `report` refuses
to start. The scores do not read the warehouse, and `check_winner` and `check_cost` still pass.
