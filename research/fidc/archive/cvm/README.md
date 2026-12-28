# Archived CVM monthly experiments

This code trains the two historical model families from prepared monthly records. The [aggregate results](../../results/cvm/) cover the original V + VI definition and a separate VI-only population. Only the V + VI LightGBM A and B baseline comparison belongs to the [original study](../../../../docs/FIDC_CONTAGION.md). Later comparisons reused its test window.

## Local inputs

Put normalized CSVs in `archive/cvm/cvm_work/` under `research/fidc`. Use stable string keys, months formatted as `YYYY-MM` from January 2021 through October 2026, amounts in reais and blank cells for missing values. No account or download is required by this code.

- `aging.csv` contains one row per `fund,month`. Supply `V_od,V_due,V_od90,V_due30` and the same four columns prefixed with `VI_`. They hold overdue balances, future balances, balances overdue by more than 90 days and balances due within 30 days. VI-only runs ignore the V amounts.
- `edges.csv` contains `fund,month,cedente,share`. Use disclosed corporate originators with shares in (0, 100] percent. Repeated paths keep the largest share.
- `extra.csv` is only needed for expanded variants. Supply `fund,month` and the selected fields in [fields.py](fields.py). Use untransformed fractional ratios for `_nav` columns. Training applies signed log1p. Document variants also require `fnet_age,fnet_rating,fnet_rule,fnet_fact`, each the log1p count of filings delivered from month *m* − 2 through *m*. These counts measure filing activity. They cannot identify contractual thresholds.

## Run

From the repository root, use the shared research dependencies. The first training command runs both populations with only the two required CSVs.

```sh
cd research/fidc
python -m pip install -r requirements.txt
python -m archive.cvm.train lgb base
python -m archive.cvm.train demo base
```

To reproduce the full comparison, supply all optional columns and run the remaining commands in the same directory.

```sh
python -m archive.cvm.train lgb new silo all doc complete
python -m archive.cvm.train demo all complete
python -m archive.cvm.train groups
python -m archive.cvm.analyze
```

The archived label `silo` selects the seven extended fields. The `all` variant combines both feature groups and `complete` adds filing activity. VI omits the retained early-payment field. Outputs, including row-level predictions, stay in the ignored `archive/cvm/cvm_results/` directory. Aggregate CSVs alone cannot retrain the models.

## Interpretation and checks

Training uses April 2021 through May 2023. Test months run from January 2024 through March 2026. Reports for month *m* are assumed available in *m* + 1. The event window covers *m* + 2 through *m* + 7. Later corrections to filings can affect the historical inputs. Eligibility requires three observed future months, so queue sizes reflect the evaluable cohort.

The `lgb` family fits tabular A and graph-feature B separately. C learns a correction on A's in-sample training logits. The `demo` family uses neural A and two learned corrections. These archived fits predate temporal cross-fitting. Gini pools the test rows. Monthly capture counts events in the highest-scoring 10% rounded up, breaking ties by ascending fund key.

Run offline checks from `research/fidc`. Training tests generate artificial portfolios in a temporary directory.

```sh
python -m unittest archive.cvm.check_metrics archive.cvm.check_training -v
```
