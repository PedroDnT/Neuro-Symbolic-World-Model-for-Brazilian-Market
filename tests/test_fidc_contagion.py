"""Offline checks of the FIDC panel rules (docs/FIDC_CONTAGION.md)."""
import numpy as np
import pandas as pd

from src.fidc.contagion import build_panel


def _aging(rows):
    cols = ["V_due", "V_due30", "V_od", "V_od90", "VI_due", "VI_due30", "VI_od", "VI_od90"]
    out = []
    for fund, month, od, due in rows:
        r = dict.fromkeys(cols, np.nan)
        r.update(fund=fund, month=month, V_od=od, V_due=due, V_od90=0.0, V_due30=0.0)
        out.append(r)
    return pd.DataFrame(out)


def _months(n, start="2022-01"):
    return [str(pd.Period(start, "M") + k) for k in range(n)]


def test_target_and_neighbours():
    ms = _months(12)
    # Fund a: d goes from 0.10 to 0.20 at month 5 (a rise of 10 points).
    a = [("a" * 14, m, 2e6 if i < 5 else 4e6, 18e6 if i < 5 else 16e6) for i, m in enumerate(ms)]
    # Fund b: flat d = 0.05, shares an originator with a.
    b = [("b" * 14, m, 1e6, 19e6) for m in ms]
    # Fund c: too small (receivables below R$ 10 million), never a row.
    c = [("c" * 14, m, 1e5, 1e6) for m in ms]
    ag = _aging(a + b + c)
    ed = pd.DataFrame([dict(fund=f, month=m, cedente="12345678000199", share=50.0)
                       for f in ("a" * 14, "b" * 14) for m in ms])
    p = build_panel(ag, ed).set_index(["fund", "month"])

    assert ("c" * 14) not in p.index.get_level_values(0)
    # Row needs d at m - 3: first row is month index 3.
    assert p.loc["a" * 14].index.min() == ms[3]
    # At month 3 the rise inside m+2..m+7 is 0.20 - 0.10.
    assert abs(p.loc[("a" * 14, ms[3]), "max_rise"] - 0.10) < 1e-9
    # Fewer than 3 known months ahead: dropped.
    assert ms[10] not in p.loc["a" * 14].index
    # b sees a as its only neighbour, with a's own Δ3 d.
    row = p.loc[("b" * 14, ms[6])]
    assert row["nb_n"] == 1
    assert abs(row["nb_dchg3_mean"] - 0.10) < 1e-9
    assert row["n_cedentes"] == 1 and row["top_cedente_share"] == 50.0


def test_cpf_originators_are_not_edges():
    ms = _months(10)
    ag = _aging([(f * 14, m, 1e6, 19e6) for f in "ab" for m in ms])
    ed = pd.DataFrame([dict(fund=f * 14, month=m, cedente="12345678901", share=50.0)
                       for f in "ab" for m in ms])
    # build_panel trusts load() to drop CPFs; check load's filter rule on its own.
    kept = ed[(ed["cedente"].str.len() == 14) & (ed["share"] > 0) & (ed["share"] <= 100)]
    p = build_panel(ag, kept)
    assert (p["nb_n"] == 0).all()
