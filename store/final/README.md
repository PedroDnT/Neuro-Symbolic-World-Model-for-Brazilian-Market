# Final facts and warehouse of round 1b

Written by `python -m src.evalset.final store/benchmark_1b store/final`. Do not edit these files by hand.

The facts are the text run of the winner of the benchmark, T2 (`mistralai/mistral-5-flash`): the run
that was scored, built again from its saved replies. No new call was made, because a new run gives other
answers. `ledger.json` holds the 33 entries of the benchmark ledger that paid these
replies, US$ 0.14505144984. This is not a new spend: do not add it to the cost of the benchmark.

| File | What it is |
| --- | --- |
| `facts/` | the saved replies (`runs/`), and the records that the check accepted, 1 file per table |
| `warehouse.duckdb` | the DuckDB file, built from `facts/` |
| `quality.csv` | for each company and table: how good the data is, and when not to trust it |
| `ledger.json` | what the replies cost |

Rows: company 25, covenant 100, debt_line 700, document 25, extraction_run 25, maturity_bucket 292, page 526.

## Quality: score 0.938, averages of 25 companies

| Table | Precision | Recall | F1 |
| --- | --- | --- | --- |
| debt_line | 0.908 | 0.894 | 0.900 |
| maturity_bucket | 0.942 | 0.937 | 0.933 |
| covenant | 0.980 | 0.980 | 0.980 |

Look at `quality.csv` before you use a company. `records` can be more than `pairs` plus `wrong`: a record on
the set-aside list of the gold is not scored, and a covenant that is printed twice counts once.

Do not trust these tables (F1 at or under 0.5, or no gold):

- VALE S.A. (4170), maturity_bucket: F1 is 0.000 (wrong records: 0, missing items: 6)
- CPFL ENERGIA S.A. (18660), debt_line: the tables of the filing are pictures, so there is no gold and no record
- CPFL ENERGIA S.A. (18660), maturity_bucket: the tables of the filing are pictures, so there is no gold and no record
- PRIO S.A. (22187), debt_line: F1 is 0.000 (wrong records: 0, missing items: 15)
- AZUL S.A. (24112), debt_line: F1 is 0.000 (wrong records: 0, missing items: 16)
- J&F S.A. (28142), covenant: F1 is 0.500 (wrong records: 2, missing items: 2)

## Build again

`python -m src.evalset.check_rebuild store/final` builds everything again and compares the bytes. Use the
DuckDB version of `requirements.txt`: another version can write other bytes.
