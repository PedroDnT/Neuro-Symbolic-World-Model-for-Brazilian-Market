# Brazilian market research with public filings

This repository connects Brazilian funds, companies, financial instruments and the documents behind each observation. It includes a linked evidence store, a study of delinquency in credit receivables funds (FIDCs) and a completed study of corporate exposure to currency shocks.

| Start here | What you can do |
| --- | --- |
| [Study summary](docs/STUDY_SUMMARY.md) | Read what we did, what passed, what failed and what was not done. |
| [FIDC results](docs/FIDC_RESEARCH.md) · [Offline dashboard](research/fidc/index.html) | Compare three models and inspect how many events each monthly review queue captured. Download the raw HTML and open it locally. |
| [Research code](research/fidc/README.md) · [Synthetic lab](research/fidc/synthetic/README.md) | Check the published aggregates, replay the models with the frozen inputs or explore simulated shocks. |
| [Source map](store/sources/README.md) · [Linked evidence](src/linked/) | Find a filing, its identifiers and the evidence for a relationship. The Portuguese catalog covers 137 sources and prioritizes 62. |
| [FX case study](docs/CASE_STUDY.md) · [Stress-test notebook](notebooks/stress_test_demo.ipynb) | Review four failed tests and the leverage screen that remains useful. |
| [Documentation index](docs/README.md) · [Project plan](plan.md) | Navigate the research, extraction benchmarks and proposed work. |

## Do links between funds improve credit screening?

The [original study](docs/FIDC_CONTAGION.md) found **0.610 Gini using a fund's own data and 0.609 with network features**, across 51,827 test observations. Shared originators failed the registered test for improvement.

The follow-up studies use a separate cohort with dated filings. Each month the models rank eligible funds for review before outcomes are known. Across 27 months there were 446 slots and 998 observed events. Adding the distance to a fund's minimum subordination requirement changed the number of events captured as follows.

| Model | Without the margin | With the margin | Change |
| --- | ---: | ---: | ---: |
| Tabular | 233 | 227 | −6 |
| Tabular with graph features | 220 | 219 | −1 |
| Learned relational correction | 205 | 200 | −5 |

All three paired intervals for the change include zero. The [methods and results](docs/FIDC_RESEARCH.md) explain the smaller sample, the time split and a separate ten-feature control. The [interactive simulation](research/fidc/synthetic/) uses generated funds and explicit assumptions about transmission.

## Reading the filings

The [obligations pilot](store/obligations_all/README.md) compared two readings of 30 companies' filings. The models agreed on 233 facts, left 158 for review and refused 89. Agreement alone does not verify a fact. The [larger extraction plan](docs/PLAN_OBLIGATIONS_SCALE.md) and [trustee report proposal](docs/SILO_TRUSTEE_REPORTS.md) describe work beyond this pilot.

## Corporate stress tests

The FX research stopped in December 2026 after four registered tests failed. The signed model won in two of nine shock quarters. The extraction method explained the apparent hedge gap, one Oi quarter drove the sensitivity result, and the credit-event test gave p = 0.27. See the [test rules](docs/IMPROVEMENTS.md) and [credit-event study](docs/DEEP_STUDY.md).

The pipeline builds `data/debt_profile.csv` for about 100 non-financial B3 companies with quotations and reconciled totals. The [pass-through estimate](src/evaluation/pass_through.py) of about 0.67 is fragile. One link between Petrobras and Braskem drives much of the [25% to 53% upper bound on additional losses](src/evaluation/contagion_bound.py). Use the [stress test](src/simulator/stress_test.py) to examine leverage. Its predictive accuracy for FX losses remains unproven.

## Run locally

The FIDC dashboard opens directly in a browser. Its [build and replay instructions](research/fidc/README.md) use a separate environment. For the original corporate project, start at the repository root.

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m pytest -q
```

The original public data download takes about 600 MB. It uses CVM filings and registers, BCB series and B3 quotations. Follow the [full run order](docs/DETAILS.md) before running the simulator. LLM extraction requires `OPENAI_API_KEY` and incurs charges.

```bash
.venv/bin/python -m src.data_ingestion.fetch_macro
.venv/bin/python -m src.data_ingestion.fetch_cvm
.venv/bin/python -m src.data_ingestion.universe
.venv/bin/python -m src.data_ingestion.fetch_fre
# After the extraction and preparation steps in docs/DETAILS.md
.venv/bin/python -m src.simulator.stress_test --selic 3.0 --ptax-pct 15
```
