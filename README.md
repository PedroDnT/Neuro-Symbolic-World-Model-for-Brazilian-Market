# Brazilian Macro-Corporate Contagion Engine

**Status: frozen.** This project asked if public filings can show which Brazilian listed companies a dollar shock will hurt, and if the damage spreads between companies. 5 pre-registered tests failed, so nothing here predicts FX losses or credit events.

Read the 1-page summary first: [`docs/CASE_STUDY.md`](docs/CASE_STUDY.md).

## Active work

The contagion project is frozen. The work now is on market data that nobody reads:

- [`store/sources/README.md`](store/sources/README.md) (in Portuguese): a map of 137 sources, with 62 that are worth reading and the order to do it.
- [`docs/SILO_TRUSTEE_REPORTS.md`](docs/SILO_TRUSTEE_REPORTS.md): the plan to load the reports of the trustees in SILO-BZ. It is a proposal.
- [`docs/PLAN_OBLIGATIONS_SCALE.md`](docs/PLAN_OBLIGATIONS_SCALE.md): the plan and the price to read what 272 more companies owe outside the loan note. It is a proposal.
- [`src/linked/`](src/linked/): a store that links companies, instruments, documents and facts, each fact with its evidence.
- [`plan.md`](plan.md): the plan and its state.

## What is useful here

1. **Audited debt data** (`data/debt_profile.csv`): floating-rate, IPCA-linked and unswapped foreign-currency debt in reais for about 100 non-financial B3 companies. An LLM read the debt notes. Each line has a verbatim quote, and the totals are checked against the filed figures.
2. **Dollar pass-through** (`src/evaluation/pass_through.py`): about 0.67 of a dollar move on FX loans shows in the financial result in the same quarter. This result is fragile.
3. **Contagion bound** (`src/evaluation/contagion_bound.py`): in the worst case, known links between companies add 25 % to 53 % to the direct loss of a dollar shock. 1 link (Petrobras against Braskem) decides most of it.
4. **Stress-test screen** (`src/simulator/stress_test.py`): give a shock and get a ranked table with an audit trail for each number. Use it as a leverage screen, not as an FX-risk measure.

## The tests

Each pass rule was committed before the outcome was computed.

| Test | Result |
|---|---|
| Signed FX layer against simple baselines (9 dollar-shock quarters) | Failed: 2 wins of 9 |
| Hedge gap from the debt notes | Failed: the findings came from the method, not from hedges |
| Stated FX sensitivity against 2025 results | Failed: 1 Oi quarter decides the result |
| Stated FX sensitivity against credit events after the 2015 and 2020 shocks | Failed: p 0.27 |
| FIDC funds: does stress at shared originators predict delinquency? | Failed: no lift over the fund's own history |

## Quick start

```bash
python3.12 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/pytest -q                                      # offline tests

# Public data (about 15 minutes, about 600 MB)
.venv/bin/python -m src.data_ingestion.fetch_macro
.venv/bin/python -m src.data_ingestion.fetch_cvm
.venv/bin/python -m src.data_ingestion.universe
.venv/bin/python -m src.data_ingestion.fetch_fre

# Stress test (needs the steps in docs/DETAILS.md first)
.venv/bin/python -m src.simulator.stress_test --selic 3.0 --ptax-pct 15
```

The LLM extraction needs `OPENAI_API_KEY` and costs money. The full run order is in [`docs/DETAILS.md`](docs/DETAILS.md).

## Where to read more

| File | What it holds |
|---|---|
| `docs/CASE_STUDY.md` | 1-page summary and lessons |
| `docs/DETAILS.md` | How the engine works, results, test findings, limits |
| `docs/IMPROVEMENTS.md` | The FX tests, their rules and reviews |
| `docs/DEEP_STUDY.md` | The credit-event test |
| `docs/FIDC_CONTAGION.md` | The FIDC fund test |
| `docs/GOLD_DATA.md` | Index of the human-reviewed data (the benchmark gold set) |
| `docs/EXTRACTION_HANDOFF.md` | How the extraction works, for reuse elsewhere |
| `notebooks/stress_test_demo.ipynb` | Demo |

## Data sources

All public: CVM open data (DFP, ITR, FRE, FCA, FIDC monthly reports and the company register), the BCB time series system, and the B3 quotation history.
