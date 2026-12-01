"""The step 8 blind test on built data. No download."""
import numpy as np
import pandas as pd
import pytest

from src.evaluation import stated_sensitivity_test as st

Q = st.QUARTERS


def itr_row(cd, refer, start, end, value, version=1, scale="MIL", label="Resultado Financeiro", code="3.06"):
    return {"CD_CVM": str(cd), "DT_REFER": refer, "DT_INI_EXERC": start, "DT_FIM_EXERC": end, "VERSAO": str(version),
            "CD_CONTA": code, "DS_CONTA": label, "ORDEM_EXERC": "ÚLTIMO", "MOEDA": "REAL", "ESCALA_MOEDA": scale,
            "VL_CONTA": str(value)}


def test_quarters_are_3_month_values_of_the_latest_version():
    rows = pd.DataFrame([
        itr_row(1, "2025-03-31", "2025-01-01", "2025-03-31", -10),
        itr_row(1, "2025-06-30", "2025-04-01", "2025-06-30", -20),
        itr_row(1, "2025-06-30", "2025-01-01", "2025-06-30", -30),  # year to date: not used
        itr_row(1, "2025-06-30", "2025-04-01", "2025-06-30", -25, version=2),
        itr_row(1, "2025-09-30", "2025-07-01", "2025-09-30", -5, label="Imposto de Renda"),  # wrong label
    ])
    out = st.quarterly_result(rows).set_index("quarter")["fin_result"]
    assert out[pd.Timestamp("2025-03-31")] == -10000.0
    assert out[pd.Timestamp("2025-06-30")] == -25000.0
    assert pd.Timestamp("2025-09-30") not in out.index


def frozen(n=25, k=-1e6):
    return pd.DataFrame({"cd_cvm": range(n), "ticker": [f"T{i}" for i in range(n)], "stated_brl_per_1pct": k * (1 + np.arange(n) % 3),
                         "assets_2024": 1e9, "normal_fin_result_2024": -5e6})


def test_a_true_statement_passes_and_noise_fails():
    shocks = pd.Series([-0.07, -0.05, -0.025], index=Q)
    f = frozen()
    rng = np.random.default_rng(0)
    truth = pd.DataFrame([{"cd_cvm": i, "quarter": q, "fin_result": -5e6 + f.loc[i, "stated_brl_per_1pct"] * 100 * shocks[q] + rng.normal(0, 1e5)}
                          for i in range(25) for q in Q])
    _, result = st.score(f, truth, shocks)
    assert result["passed"] and result["skill"] > 0.9
    noise = truth.assign(fin_result=-5e6 + rng.normal(0, 5e6, len(truth)))
    _, result = st.score(f, noise, shocks)
    assert not result["passed"]


def test_too_few_companies_fail():
    shocks = pd.Series([-0.07, -0.05, -0.025], index=Q)
    f = frozen(n=10)
    truth = pd.DataFrame([{"cd_cvm": i, "quarter": q, "fin_result": -5e6 + f.loc[i, "stated_brl_per_1pct"] * 100 * shocks[q]} for i in range(10) for q in Q])
    _, result = st.score(f, truth, shocks)
    assert result["skill"] == pytest.approx(1.0) and not result["passed"]
