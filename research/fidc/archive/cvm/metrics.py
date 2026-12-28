"""Retrospective evaluation of a fixed, labeled test cohort of fund-months.

Supply held-out scores computed using information available by each prediction
date. This module cannot verify upstream feature dates or detect restatements.
The review budget is calculated on the supplied cohort, not on a reconstruction
of every fund that would have existed at the time of the decision.
"""
import numpy as np
import pandas as pd

MODELS = ("A", "B", "C")
REQUIRED = ["fund", "month", "y", *MODELS]


def _validate(df):
    if not isinstance(df, pd.DataFrame):
        raise TypeError("Expected a pandas DataFrame")
    if not df.columns.is_unique:
        raise ValueError("Column names must be unique")
    missing = [key for key in REQUIRED if key not in df.columns]
    if missing:
        raise ValueError(f"Missing columns: {missing}")
    if df.empty:
        raise ValueError("Empty evaluation cohort")
    work = df[REQUIRED].copy().reset_index(drop=True)
    if work.isna().any().any():
        raise ValueError("Missing keys, labels or model scores")
    work["fund"] = work["fund"].astype(str).str.strip()
    if work["fund"].eq("").any():
        raise ValueError("Empty fund identifier")
    if not work["month"].astype(str).str.fullmatch(r"[0-9]{4}-(?:0[1-9]|1[0-2])").all():
        raise ValueError("month must be YYYY-MM")
    work["month"] = work["month"].astype(str)
    if work.duplicated(["fund", "month"]).any():
        raise ValueError("Duplicate fund-month key")
    if not work["y"].isin([0, 1]).all() or pd.api.types.is_complex_dtype(work["y"]):
        raise ValueError("y must be binary (0 or 1)")
    work["y"] = work["y"].astype(int)
    for key in MODELS:
        values = pd.to_numeric(work[key], errors="coerce")
        if (pd.api.types.is_complex_dtype(values)
                or pd.api.types.is_datetime64_any_dtype(work[key])
                or pd.api.types.is_timedelta64_dtype(work[key])
                or not np.isfinite(values.to_numpy(dtype=float, na_value=np.nan)).all()):
            raise ValueError(f"{key} must contain finite real scores")
        work[key] = values
    return work


def _auc(y, scores):
    """Mann-Whitney AUC with half credit for tied positive-negative pairs."""
    pos = int(y.sum())
    neg = len(y) - pos
    if not pos or not neg:
        return np.nan
    ranks = scores.rank(method="average", ascending=True)
    return float((ranks[y.eq(1)].sum() - pos * (pos + 1) / 2) / (pos * neg))


def _row(group, model, reviews, captured):
    n = len(group)
    events = int(group["y"].sum())
    auc = _auc(group["y"], group[model])
    return dict(n=n, events=events, reviews=reviews, captured=captured,
                misses=events-captured, false_alerts=reviews-captured,
                precision=captured/reviews, recall=captured/events if events else np.nan,
                auc=auc, gini=2*auc-1)


def summarize(df):
    """Return (overview, monthly) DataFrames for scores A, B and C.

    For each model, rank the same eligible fund-months within each month by
    descending score and then lexicographic fund ID. Review ceil(n / 10).
    The overview pools all test rows for AUC/Gini and sums the selections made
    month by month for precision/recall. Undefined metrics are NaN.
    """
    work = _validate(df)
    monthly, overview = [], []
    for model in MODELS:
        reviewed_total = captured_total = 0
        for month, group in work.groupby("month", sort=True):
            k = (len(group) + 9) // 10
            # Only current scores and identifiers affect selection. Labels enter
            # after membership of the review queue has been fixed.
            selected = group[[model, "fund"]].sort_values(
                [model, "fund"], ascending=[False, True]).index[:k]
            captured = int(group.loc[selected, "y"].sum())
            reviewed_total += k
            captured_total += captured
            monthly.append(dict(model=model, month=month,
                                **_row(group, model, k, captured)))
        overview.append(dict(model=model,
                             **_row(work, model, reviewed_total, captured_total)))
    return pd.DataFrame(overview), pd.DataFrame(monthly)
