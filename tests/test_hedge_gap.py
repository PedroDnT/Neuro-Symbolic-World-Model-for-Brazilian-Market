"""The step 7 hedge gap on built data. No download."""
import numpy as np
import pandas as pd
import pytest

from src.evaluation import hedge_gap as hg

QUARTERS = pd.date_range("2018-12-31", "2024-12-31", freq="QE")


def built(seed=0, hidden=-0.3, firms=60):
    """Firm 0 has hidden exposure `hidden`; firm 1 has stated FX debt that revalues fully; others none."""
    rng = np.random.default_rng(seed)
    moves = rng.normal(0, 0.06, len(QUARTERS))
    moves[[22, 24]] = [0.113, 0.137]  # 2024 Q2 and 2024 Q4 as large moves
    ptax = 4.0 * np.cumprod(1 + np.r_[0.0, moves[1:]])
    macro = pd.DataFrame({"quarter": QUARTERS, "PTAX": ptax})
    shock = pd.Series(np.r_[np.nan, moves[1:]], index=QUARTERS)
    rows, profile = [], []
    for i in range(firms):
        e = 0.2 if i == 1 else 0.0
        extra = hidden if i == 0 else 0.0
        profile.append({"cd_cvm": i, "ticker": f"T{i}", "fx_debt_brl": e * 1e9, "status": "ok"})
        for q in QUARTERS[1:]:
            s = shock[q]
            y = -0.01 + (-e + extra) * s + rng.normal(0, 0.001)
            rows.append({"cd_cvm": i, "quarter": q, "fin_result_q": y * 1e9, "oci_hedge_q": 0.0,
                         "suspect_q": False, "total_assets_lag": 1e9})
    statements = pd.DataFrame({"cd_cvm": range(firms), "quarter": pd.Timestamp("2024-12-31"), "total_assets": 1e9})
    return pd.DataFrame(rows), macro, pd.DataFrame(profile), statements


def test_hidden_exposure_and_a_fully_stated_debt_are_told_apart():
    panel, macro, profile, statements = built()
    table = hg.report(hg.observed(panel, macro), hg.stated_exposure(profile, statements)).set_index("ticker")
    assert table.loc["T0", "class"] == "hidden exposure"
    assert table.loc["T0", "gap"] == pytest.approx(-0.3, abs=0.02)
    assert table.loc["T1", "class"] == "consistent with the note"  # its loss matches the note
    assert table.loc["T0", "extra_loss_brl_mn_per_10pct"] == pytest.approx(30.0, abs=3.0)


def test_the_validation_passes_when_the_gap_persists():
    panel, macro, profile, statements = built(hidden=-0.5)
    _, result = hg.validate(hg.observed(panel, macro), hg.stated_exposure(profile, statements))
    assert result["firms"] == 60 and result["event_quarters"] == 2
    assert result["skill"] > 0.1 and result["passed"]


def test_no_gap_gives_no_skill():
    panel, macro, profile, statements = built(hidden=0.0)
    _, result = hg.validate(hg.observed(panel, macro), hg.stated_exposure(profile, statements))
    assert abs(result["skill"]) < 0.05 and not result["passed"]


def test_hc1_slope():
    x = np.array([-0.1, 0.0, 0.1, 0.2, -0.2])
    b, se = hg.slope_hc1(x, 2.0 * x + 1.0)
    assert b == pytest.approx(2.0) and se == pytest.approx(0.0, abs=1e-12)


def test_shrinkage_pulls_noisy_gaps_toward_0():
    gap = pd.Series([0.5, -0.5, 0.1, -0.1])
    se = pd.Series([0.01, 0.01, 0.3, 0.3])  # tau2 = 0.173 - 0.045 = 0.128
    shrunk = hg.shrink(gap, se)
    assert shrunk[0] == pytest.approx(0.5, abs=0.01)  # precise: kept
    assert shrunk[2] == pytest.approx(0.1 * 0.128 / (0.128 + 0.09), abs=0.005)  # noisy: pulled toward 0


@pytest.mark.parametrize("gap, se, n, expected", [
    (-0.2, 0.05, 20, "hidden exposure"), (0.2, 0.05, 20, "offset"),
    (-0.04, 0.001, 20, "consistent with the note"), (-0.2, 0.2, 20, "consistent with the note"),
    (-0.2, 0.05, 8, "too few quarters"),
])
def test_classes(gap, se, n, expected):
    assert hg.classify(gap, se, n) == expected


def test_only_universe_companies_are_used():
    _, _, profile, statements = built(firms=4)
    exposure = hg.stated_exposure(profile, statements, pd.Series([0, 1, 2]))
    assert set(exposure["cd_cvm"]) == {0, 1, 2}
