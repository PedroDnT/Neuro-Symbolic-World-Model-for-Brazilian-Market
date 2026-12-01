"""Build src/evaluation/stated_sensitivity_frozen.json, the step 8 predictions (docs/IMPROVEMENTS.md).

Usable companies: reviewed net figure (dollar or all currencies), high or medium confidence, quote
found in the source pages; CSN excluded (doubtful scale). For each: the stated effect on the
financial result per 1 % dollar rise, total assets at 2024 Q4, and the mean quarterly financial
result of 2024. This script was added after the run (RE5) so that the frozen file can be rebuilt.

Run: python -m src.evaluation.freeze_stated_sensitivity
"""
from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from src.data_ingestion.download import DATA_DIR

HERE = Path(__file__).parent
REVIEWED = HERE.parent / "extraction" / "fx_sensitivity_reviewed.json"
EXCLUDED = {"CSNA3": "reviewer found the scale doubtful"}


def build() -> pd.DataFrame:
    reviewed = pd.DataFrame(json.loads(REVIEWED.read_text()))
    core = reviewed[reviewed.usable & reviewed.scope.isin(["net_usd", "net_all_fx"])
                    & reviewed.confidence.isin(["high", "medium"]) & reviewed.quote_found]
    core = core[~core.ticker.isin(EXCLUDED)].merge(pd.read_csv(DATA_DIR / "universe.csv")[["cd_cvm", "ticker"]], on="ticker")
    panel = pd.read_csv(DATA_DIR / "filed_panel.csv", parse_dates=["quarter"])
    statements = pd.read_csv(DATA_DIR / "cvm_quarterly.csv", parse_dates=["quarter"])
    assets = statements[statements.quarter == "2024-12-31"].drop_duplicates("cd_cvm").set_index("cd_cvm")["total_assets"]
    year = panel[(panel.quarter >= "2024-01-01") & (panel.quarter <= "2024-12-31")]
    normal = year.groupby("cd_cvm")["fin_result_q"].agg(["mean", "count"])
    core = core.assign(stated_brl_per_1pct=core.effect_on_profit_brl / core.rise_pct,
                       assets_2024=core.cd_cvm.map(assets),
                       normal_fin_result_2024=core.cd_cvm.map(normal["mean"]),
                       normal_quarters=core.cd_cvm.map(normal["count"]).fillna(0).astype(int))
    return core[["ticker", "cd_cvm", "scope", "rise_pct", "effect_on_profit_brl", "stated_brl_per_1pct",
                 "assets_2024", "normal_fin_result_2024", "normal_quarters"]]


if __name__ == "__main__":
    built = build()
    frozen = pd.DataFrame(json.loads((HERE / "stated_sensitivity_frozen.json").read_text())).set_index("ticker")
    built = built.set_index("ticker")
    numbers = ["stated_brl_per_1pct", "assets_2024", "normal_fin_result_2024"]
    same = sorted(built.index) == sorted(frozen.index) and all(
        ((built[c] - frozen.loc[built.index, c]).abs() <= 1e-6 * frozen.loc[built.index, c].abs().clip(lower=1)).all() for c in numbers)
    print(f"{len(built)} companies; matches the committed frozen file: {same}")
