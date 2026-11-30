"""Step 8 of docs/IMPROVEMENTS.md: a blind test of the companies' own stated FX sensitivity.

Each company states in its 2024 notes how much a dollar rise changes its financial result.
This test asks whether that statement predicted the abnormal financial result of 2025 Q1 to Q3,
filings that the project had not read when the rule and the predictions were frozen
(src/evaluation/stated_sensitivity_frozen.json).

Run: python -m src.evaluation.stated_sensitivity_test
Writes data/stated_sensitivity_test.csv (1 row per company and quarter).
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from src.data_ingestion.download import DATA_DIR, RAW_DIR
from src.data_ingestion.fetch_cvm import normalize_text, _read
from src.data_ingestion.fetch_macro import fetch_series

FROZEN = Path(__file__).with_name("stated_sensitivity_frozen.json")
QUARTERS = [pd.Timestamp("2025-03-31"), pd.Timestamp("2025-06-30"), pd.Timestamp("2025-09-30")]
PASS_SKILL, PASS_RANK, MIN_COMPANIES = 0.10, 0.20, 20
SCALE = {"MIL": 1000.0, "UNIDADE": 1.0}


def quarterly_result(rows: pd.DataFrame) -> pd.DataFrame:
    """The financial result (3.06) of each company and 2025 quarter: Q1 = year to date, Q2 and Q3 = 3 months.

    `rows` are ITR DRE rows (CVM columns) of 1 scope, already limited to the chosen companies.
    """
    frame = rows[(rows["CD_CONTA"] == "3.06") & (rows["ORDEM_EXERC"] == "ÚLTIMO") & (rows["MOEDA"] == "REAL")].copy()
    frame = frame[frame["DS_CONTA"].map(normalize_text).str.startswith("resultado financeiro")]
    frame["cd_cvm"] = frame["CD_CVM"].astype(int)
    frame["quarter"] = pd.to_datetime(frame["DT_REFER"])
    frame["start"] = pd.to_datetime(frame["DT_INI_EXERC"])
    frame["end"] = pd.to_datetime(frame["DT_FIM_EXERC"])
    frame["versao"] = frame["VERSAO"].astype(int)
    frame = frame[frame["end"] == frame["quarter"]]
    frame = frame[frame["versao"] == frame.groupby(["cd_cvm", "quarter"])["versao"].transform("max")]
    three_months = (frame["end"] - frame["start"]).dt.days.between(80, 100)
    frame = frame[three_months]  # Q1: its year to date is 3 months; Q2, Q3: the 3-month row
    frame["value"] = pd.to_numeric(frame["VL_CONTA"]) * frame["ESCALA_MOEDA"].map(SCALE)
    if frame["value"].isna().any():
        raise ValueError("unknown ESCALA_MOEDA in the 2025 ITR rows")
    return frame.groupby(["cd_cvm", "quarter"], as_index=False)["value"].first().rename(columns={"value": "fin_result"})


def score(frozen: pd.DataFrame, realized: pd.DataFrame, shocks: pd.Series) -> tuple[pd.DataFrame, dict]:
    rows = realized.merge(frozen, on="cd_cvm").assign(s=lambda f: f["quarter"].map(shocks))
    rows["a"] = (rows["fin_result"] - rows["normal_fin_result_2024"]) / rows["assets_2024"]
    rows["p"] = rows["stated_brl_per_1pct"] * 100 * rows["s"] / rows["assets_2024"]
    skill = float(1 - ((rows["a"] - rows["p"]) ** 2).sum() / (rows["a"] ** 2).sum())
    rank = float(rows["p"].rank().corr(rows["a"].rank()))
    companies = int(rows["cd_cvm"].nunique())
    result = {"skill": skill, "rank_corr": rank, "companies": companies, "company_quarters": len(rows)}
    result["passed"] = skill >= PASS_SKILL and rank >= PASS_RANK and companies >= MIN_COMPANIES
    return rows, result


def hedge_gaps(rows: pd.DataFrame) -> pd.DataFrame:
    """Realized slope of the abnormal result on the dollar move (per 1 %), over the stated one. Descriptive only."""
    out = []
    for ticker, part in rows.groupby("ticker"):
        x = 100 * part["s"].to_numpy()
        y = part["a"].to_numpy() * part["assets_2024"].iloc[0]
        realized = float((x * y).sum() / (x * x).sum())
        stated = float(part["stated_brl_per_1pct"].iloc[0])
        out.append({"ticker": ticker, "stated_brl_mn_per_1pct": stated / 1e6, "realized_brl_mn_per_1pct": realized / 1e6,
                    "realized_over_stated": realized / stated if stated else np.nan})
    return pd.DataFrame(out).sort_values("ticker")


def main() -> pd.DataFrame:
    frozen = pd.DataFrame(json.loads(FROZEN.read_text()))
    ptax = fetch_series("PTAX", 1, "2024-12-01", "2025-09-30").resample("QE").last()
    shocks = ptax.pct_change().reindex(QUARTERS)
    parts = []
    for scope in ("con", "ind"):
        raw = _read("itr", 2025, "DRE", scope, {"3.06"})
        parts.append(quarterly_result(raw[raw["CD_CVM"].astype(int).isin(frozen["cd_cvm"])]).assign(scope=scope))
    both = pd.concat(parts, ignore_index=True)
    realized = both.sort_values("scope").drop_duplicates(["cd_cvm", "quarter"], keep="first")  # con before ind
    zip_path = RAW_DIR / "cvm" / "itr_cia_aberta_2025.zip"
    print("itr_cia_aberta_2025.zip sha256:", hashlib.sha256(zip_path.read_bytes()).hexdigest())
    rows, result = score(frozen, realized[realized["quarter"].isin(QUARTERS)], shocks)
    rows.to_csv(DATA_DIR / "stated_sensitivity_test.csv", index=False, date_format="%Y-%m-%d")
    pd.set_option("display.width", 200)
    print("PTAX moves:", shocks.round(4).to_dict())
    print(hedge_gaps(rows).round(3).to_string(index=False))
    print("missing companies:", sorted(set(frozen["ticker"]) - set(rows["ticker"])))
    print("verdict:", {k: round(v, 3) if isinstance(v, float) else v for k, v in result.items()})
    return rows


if __name__ == "__main__":
    main()
