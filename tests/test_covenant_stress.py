import pytest

from src.evaluation import covenant_stress as cs

COMPANY = {"debt_short": 100, "debt_long": 300, "cash": 50, "investments": 50,
           "ebit": 80, "depreciation": -20, "fx_unhedged": 150}


def test_headroom_of_a_ceiling_and_of_a_floor():
    assert cs.headroom(cs.LEVERAGE, 3.0, 4.0) == pytest.approx(0.25)
    assert cs.headroom(cs.COVERAGE, 2.0, 1.5) == pytest.approx(0.25)
    assert cs.headroom(cs.LEVERAGE, 5.0, 4.0) < 0


def test_shocks_move_the_level_of_the_report():
    out = cs.evaluate(COMPANY, {cs.LEVERAGE: (3.0, 4.0), cs.COVERAGE: (2.0, 1.5)})
    assert out["leverage"] == pytest.approx(3.0)
    assert out["dollar_shock"] == pytest.approx(1 - 3.0 * 1.15 / 4.0)
    assert out["dollar_rise_to_breach"] == pytest.approx((4 / 3 - 1) * 300 / 150)
    # interest 100 / 2 = 50, plus 5 % of 300
    assert out["rate_shock"] == pytest.approx(1 - 1.5 / (100 / 65))


def test_rank_correlation_with_a_tie():
    assert cs.rank_correlation([1, 2, 3], [10, 20, 30]) == pytest.approx(1.0)
    assert cs.rank_correlation([1, 2, 2, 3], [4, 3, 2, 1]) < -0.8


def test_the_stored_reports_give_8_companies():
    assert len(cs.main()["rows"]) == 8
