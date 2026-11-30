"""Step 7 of docs/IMPROVEMENTS.md: the hedge gap, for credit analysts.

Does each company's filed financial result move with the dollar the way its debt note says? The
debt note gives the unswapped foreign-currency debt; full revaluation of that debt is the
accounting benchmark. The hedge gap is the slope, on the PTAX move, of what is left of the
company's financial result (plus hedge results in other comprehensive income) after the
benchmark and the common move of all companies. A negative gap is hidden FX exposure; a
positive gap is an offset. The method and the pass rule were fixed in the tracker before the
first run.

Run: python -m src.evaluation.hedge_gap
Writes data/hedge_gap.csv (1 row per company) and data/hedge_gap_validation.csv (1 row per
test quarter).
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from src.data_ingestion.download import DATA_DIR

USABLE = {"ok", "ok_no_stated_total", "ok_filed_total"}
BALANCE_DATE = pd.Timestamp("2024-12-31")
WINDOW = (pd.Timestamp("2019-01-01"), pd.Timestamp("2024-12-31"))
TRAIN = (pd.Timestamp("2019-01-01"), pd.Timestamp("2022-12-31"))
TEST = (pd.Timestamp("2023-01-01"), pd.Timestamp("2024-12-31"))
MIN_QUARTERS = 12
GAP_SIZE, GAP_T = 0.05, 2.0
EVENT_MOVE = 0.10
PASS_SKILL, PASS_FIRMS = 0.10, 50
MOVE_FOR_REPORT = 0.10  # the extra loss in reais is shown for a 10 % dollar rise


def observed(panel: pd.DataFrame, macro: pd.DataFrame) -> pd.DataFrame:
    """Rows that meet the rule, with the shock s and z = y minus the median y of the quarter."""
    shock = macro.set_index("quarter")["PTAX"].pct_change().rename("s")
    rows = panel.merge(shock, left_on="quarter", right_index=True, how="inner")
    keep = rows["fin_result_q"].notna() & rows["oci_hedge_q"].notna() & rows["s"].notna()
    keep &= ~rows["suspect_q"].astype(bool) & (rows["total_assets_lag"] > 0)
    rows = rows[keep].copy()
    rows["y"] = (rows["fin_result_q"] + rows["oci_hedge_q"]) / rows["total_assets_lag"]
    rows["z"] = rows["y"] - rows.groupby("quarter")["y"].transform("median")
    return rows[["cd_cvm", "quarter", "s", "y", "z"]].reset_index(drop=True)


def stated_exposure(profile: pd.DataFrame, statements: pd.DataFrame, universe: pd.Series | None = None) -> pd.DataFrame:
    """e = unswapped FX debt of the debt note / total assets at 2024 Q4, for the universe
    companies with a usable profile (the debt profile also holds 1 company outside it)."""
    usable = profile[profile["status"].isin(USABLE)]
    if universe is not None:
        usable = usable[usable["cd_cvm"].isin(universe)]
    usable = usable[["cd_cvm", "ticker", "fx_debt_brl"]].copy()
    usable["fx_debt_brl"] = usable["fx_debt_brl"].fillna(0.0)
    assets = statements[statements["quarter"] == BALANCE_DATE].drop_duplicates("cd_cvm").set_index("cd_cvm")["total_assets"]
    usable["assets_2024"] = usable["cd_cvm"].map(assets)
    usable = usable[usable["assets_2024"] > 0]
    usable["e"] = usable["fx_debt_brl"] / usable["assets_2024"]
    return usable.reset_index(drop=True)


def slope_hc1(x: np.ndarray, y: np.ndarray) -> tuple[float, float]:
    """Least-squares slope of y on x with an intercept, and its HC1 standard error."""
    n = len(x)
    xc = x - x.mean()
    sxx = float((xc ** 2).sum())
    if n < 3 or sxx <= 0:
        return np.nan, np.nan
    b = float((xc * (y - y.mean())).sum() / sxx)
    resid = (y - y.mean()) - b * xc
    variance = n / (n - 2) * float((xc ** 2 * resid ** 2).sum()) / sxx ** 2
    return b, float(np.sqrt(variance))


def gaps(rows: pd.DataFrame, exposure: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    """The hedge gap of each company over [start, end]."""
    window = rows[(rows["quarter"] >= start) & (rows["quarter"] <= end)]
    window = window.merge(exposure[["cd_cvm", "e"]], on="cd_cvm", how="inner")
    window = window.assign(r=window["z"] + window["e"] * window["s"])
    out = []
    for cd_cvm, part in window.groupby("cd_cvm"):
        g, se = slope_hc1(part["s"].to_numpy(), part["r"].to_numpy())
        out.append({"cd_cvm": cd_cvm, "quarters": len(part), "gap": g, "se": se})
    return pd.DataFrame(out, columns=["cd_cvm", "quarters", "gap", "se"])


def classify(gap: float, se: float, quarters: int) -> str:
    if quarters < MIN_QUARTERS or not np.isfinite(gap) or not np.isfinite(se) or se <= 0:
        return "too few quarters"
    t = gap / se
    if gap <= -GAP_SIZE and t <= -GAP_T:
        return "hidden exposure"
    if gap >= GAP_SIZE and t >= GAP_T:
        return "offset"
    return "consistent with the note"


def shrink(gap: pd.Series, se: pd.Series) -> pd.Series:
    """Empirical-Bayes shrinkage of each gap toward 0 by its reliability."""
    ok = gap.notna() & se.notna()
    tau2 = max(0.0, float(gap[ok].var(ddof=1)) - float((se[ok] ** 2).mean()))
    return (gap * tau2 / (tau2 + se ** 2)).where(ok, 0.0)


def validate(rows: pd.DataFrame, exposure: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Out-of-sample test: does the gap fitted on the training years improve on the note alone?"""
    train = gaps(rows, exposure, *TRAIN)
    train = train[train["quarters"] >= MIN_QUARTERS]
    train["shrunk"] = shrink(train["gap"], train["se"])
    test = rows[(rows["quarter"] >= TEST[0]) & (rows["quarter"] <= TEST[1])]
    test = test.merge(exposure[["cd_cvm", "e"]], on="cd_cvm").merge(train[["cd_cvm", "shrunk"]], on="cd_cvm")
    median = test["y"] - test["z"]
    note = median - test["e"] * test["s"]
    both = note + test["shrunk"] * test["s"]
    test = test.assign(error_note=(test["y"] - note) ** 2, error_both=(test["y"] - both) ** 2)
    table = test.groupby("quarter").agg(firms=("y", "size"), s=("s", "first"),
                                        sse_note=("error_note", "sum"), sse_both=("error_both", "sum")).reset_index()
    table["skill"] = 1 - table["sse_both"] / table["sse_note"]
    skill = float(1 - test["error_both"].sum() / test["error_note"].sum())
    events = table[table["s"].abs() > EVENT_MOVE]
    firms = int(test["cd_cvm"].nunique())
    result = {"skill": skill, "event_quarters": len(events), "event_skill_positive": bool((events["skill"] > 0).all()) and len(events) > 0,
              "firms": firms}
    result["passed"] = skill >= PASS_SKILL and result["event_skill_positive"] and firms >= PASS_FIRMS
    return table, result


def report(rows: pd.DataFrame, exposure: pd.DataFrame) -> pd.DataFrame:
    table = gaps(rows, exposure, *WINDOW).merge(exposure, on="cd_cvm", how="right")
    table["quarters"] = table["quarters"].fillna(0).astype(int)
    table["t"] = table["gap"] / table["se"]
    table["class"] = [classify(g, se, n) for g, se, n in zip(table["gap"], table["se"], table["quarters"])]
    table["extra_loss_brl_mn_per_10pct"] = -table["gap"] * table["assets_2024"] * MOVE_FOR_REPORT / 1e6
    columns = ["ticker", "cd_cvm", "class", "e", "gap", "se", "t", "quarters", "fx_debt_brl", "assets_2024", "extra_loss_brl_mn_per_10pct"]
    return table[columns].sort_values("gap").reset_index(drop=True)


def main() -> pd.DataFrame:
    panel = pd.read_csv(DATA_DIR / "filed_panel.csv", parse_dates=["quarter"])
    macro = pd.read_csv(DATA_DIR / "macro_quarterly.csv", parse_dates=["quarter"])
    statements = pd.read_csv(DATA_DIR / "cvm_quarterly.csv", parse_dates=["quarter"])
    universe = pd.read_csv(DATA_DIR / "universe.csv")["cd_cvm"]
    exposure = stated_exposure(pd.read_csv(DATA_DIR / "debt_profile.csv"), statements, universe)
    rows = observed(panel, macro)
    table = report(rows, exposure)
    validation, result = validate(rows, exposure)
    table.to_csv(DATA_DIR / "hedge_gap.csv", index=False)
    validation.to_csv(DATA_DIR / "hedge_gap_validation.csv", index=False, date_format="%Y-%m-%d")
    pd.set_option("display.width", 200)
    print(table["class"].value_counts().to_string())
    print(table[table["class"].isin(["hidden exposure", "offset"])].round(3).to_string(index=False))
    print(validation.round(4).to_string(index=False))
    print("validation:", {k: round(v, 3) if isinstance(v, float) else v for k, v in result.items()})
    return table


if __name__ == "__main__":
    main()
