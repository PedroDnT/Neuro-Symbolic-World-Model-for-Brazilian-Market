"""FIDC contagion test (docs/FIDC_CONTAGION.md).

Does the delinquency of funds that share an originator with fund i predict a
rise of fund i's delinquency, above its own history? The rule was committed
before this code ran; every constant below is copied from it.

    python -m src.fidc.contagion            # writes data/fidc_panel.pkl, data/fidc_result.json
"""
from __future__ import annotations

import io
import json
import re
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

RAW = Path("data/raw/fidc")
FIRST, LAST = "2021-01", "2026-10"          # 2026-11 is partial
MIN_RECEIVABLES = 10e6
RISE = 0.05
HORIZON = range(2, 8)                       # months m+2 .. m+7
MIN_KNOWN_AHEAD = 3
TRAIN = ("2021-04", "2023-05")
TEST = ("2024-01", "2026-03")
LGB = dict(n_estimators=400, learning_rate=0.03, num_leaves=31, min_child_samples=100,
           subsample=0.8, subsample_freq=1, colsample_bytree=0.8, verbose=-1)
SEEDS = (0, 1, 2)
N_BOOT = 1000

A_FEATURES = ["d", "dchg3", "dchg6", "log_recv", "over90_share", "due30_share",
              "retention_share", "top_cedente_share", "n_cedentes", "months_reported"]
NET_FEATURES = ["nb_n", "nb_dchg3_mean", "nb_dchg3_max", "nb_d_mean"]
B_FEATURES = A_FEATURES + NET_FEATURES


def month_index(s: str | pd.Series):
    p = pd.PeriodIndex(pd.Series(s).astype(str).str[:7], freq="M") if not isinstance(s, str) else pd.Period(s, "M")
    return p


def _members():
    """(zip path, member name, tab, yyyymm) for every monthly CSV in range."""
    lo, hi = FIRST.replace("-", ""), LAST.replace("-", "")
    for z in sorted(RAW.glob("inf_mensal_fidc_*.zip")):
        with zipfile.ZipFile(z) as f:
            for name in f.namelist():
                m = re.match(r"inf_mensal_fidc_tab_(I|V|VI)_(\d{6})\.csv$", name)
                if m and lo <= m.group(2) <= hi:
                    yield z, name, m.group(1), m.group(2)


def _read(z: Path, name: str) -> pd.DataFrame:
    with zipfile.ZipFile(z) as f:
        raw = f.read(name)
    df = pd.read_csv(io.BytesIO(raw), sep=";", encoding="latin1", dtype=str)
    key = "CNPJ_FUNDO_CLASSE" if "CNPJ_FUNDO_CLASSE" in df else "CNPJ_FUNDO"
    df["fund"] = df[key].str.replace(r"\D", "", regex=True).str.zfill(14)
    df["month"] = df["DT_COMPTC"].str[:7]
    return df.drop_duplicates(["fund", "month"], keep="last")


def _num(df: pd.DataFrame, col: str) -> pd.Series:
    return pd.to_numeric(df[col], errors="coerce") if col in df else pd.Series(np.nan, index=df.index)


def load():
    """Return (aging per fund-month, edges fund-month-cedente, tab I extras)."""
    tabs = {"I": [], "V": [], "VI": []}
    for z, name, tab, _ in _members():
        tabs[tab].append(_read(z, name))
    t5, t6, t1 = (pd.concat(tabs[k], ignore_index=True) for k in ("V", "VI", "I"))

    def aging(df, p):
        out = pd.DataFrame({"fund": df["fund"], "month": df["month"]})
        out[f"{p}_due"] = _num(df, f"TAB_{p}_A_VL_DIRCRED_PRAZO")
        out[f"{p}_due30"] = _num(df, f"TAB_{p}_A1_VL_PRAZO_VENC_30")
        out[f"{p}_od"] = _num(df, f"TAB_{p}_B_VL_DIRCRED_INAD")
        out[f"{p}_od90"] = sum(_num(df, f"TAB_{p}_B{k}_VL_INAD_{b}").fillna(0) for k, b in
                               zip(range(4, 11), ["120", "150", "180", "360", "720", "1080", "MAIOR_1080"]))
        out.loc[out[f"{p}_od"].isna(), f"{p}_od90"] = np.nan
        return out

    ag = aging(t5, "V").merge(aging(t6, "VI"), on=["fund", "month"], how="outer")

    rows = []
    for blk in ("A", "B"):
        for s in range(1, 10):
            c, p = f"TAB_I2{blk}12_CPF_CNPJ_CEDENTE_{s}", f"TAB_I2{blk}12_PR_CEDENTE_{s}"
            if c in t1:
                rows.append(pd.DataFrame({"fund": t1["fund"], "month": t1["month"],
                                          "cedente": t1[c].fillna("").str.replace(r"\D", "", regex=True),
                                          "share": pd.to_numeric(t1[p], errors="coerce")}))
    ed = pd.concat(rows, ignore_index=True)
    ed = ed[(ed["cedente"].str.len() == 14) & (ed["share"] > 0) & (ed["share"] <= 100)]
    return ag, ed


def build_panel(ag: pd.DataFrame, ed: pd.DataFrame, drop_cedentes=()) -> pd.DataFrame:
    df = ag.copy()
    df["t"] = pd.PeriodIndex(df["month"], freq="M").astype("int64")
    parts = ["V_od", "VI_od", "V_due", "VI_due"]
    allna = df[parts].isna().all(axis=1)
    od = df["V_od"].fillna(0) + df["VI_od"].fillna(0)
    due = df["V_due"].fillna(0) + df["VI_due"].fillna(0)
    recv = od + due
    df["recv"] = recv.where(~allna)
    df["d"] = (od / recv).where(~allna & (recv > 0))
    df["log_recv"] = np.log1p(df["recv"])
    df["over90_share"] = ((df["V_od90"].fillna(0) + df["VI_od90"].fillna(0)) / od).where(od > 0)
    df["due30_share"] = ((df["V_due30"].fillna(0) + df["VI_due30"].fillna(0)) / due).where(due > 0)
    df["retention_share"] = ((df["V_od"].fillna(0) + df["V_due"].fillna(0)) / recv).where(recv > 0)
    df = df.sort_values(["fund", "t"])
    df["months_reported"] = df.groupby("fund")["d"].transform(lambda s: s.notna().cumsum())

    dmap = df.set_index(["fund", "t"])["d"]

    def at(k):
        idx = pd.MultiIndex.from_arrays([df["fund"], df["t"] + k])
        return dmap.reindex(idx).to_numpy()

    df["d_m3"], df["d_m6"] = at(-3), at(-6)
    df["dchg3"], df["dchg6"] = df["d"] - df["d_m3"], df["d"] - df["d_m6"]
    ahead = np.column_stack([at(k) for k in HORIZON])
    known = np.isfinite(ahead).sum(axis=1)
    with np.errstate(all="ignore"):
        df["max_rise"] = np.where(known >= MIN_KNOWN_AHEAD, np.nanmax(np.where(np.isfinite(ahead), ahead, -np.inf), axis=1) - df["d"], np.nan)

    e = ed[~ed["cedente"].isin(set(drop_cedentes))].copy()
    e["t"] = pd.PeriodIndex(e["month"], freq="M").astype("int64")
    ced = e.groupby(["fund", "t"]).agg(top_cedente_share=("share", "max"), n_cedentes=("cedente", "nunique")).reset_index()
    df = df.merge(ced, on=["fund", "t"], how="left")
    df["n_cedentes"] = df["n_cedentes"].fillna(0)

    pairs = e[["fund", "t", "cedente"]].drop_duplicates()
    pairs = pairs.merge(pairs, on=["t", "cedente"], suffixes=("", "_j"))
    pairs = pairs[pairs["fund"] != pairs["fund_j"]][["fund", "t", "fund_j"]].drop_duplicates()
    nb = pairs.merge(df[["fund", "t", "d", "dchg3"]].rename(columns={"fund": "fund_j"}), on=["fund_j", "t"], how="left")
    agg = nb.groupby(["fund", "t"]).agg(nb_n=("fund_j", "nunique"), nb_dchg3_mean=("dchg3", "mean"),
                                        nb_dchg3_max=("dchg3", "max"), nb_d_mean=("d", "mean")).reset_index()
    df = df.merge(agg, on=["fund", "t"], how="left")
    df["nb_n"] = df["nb_n"].fillna(0)

    ok = df["d"].notna() & df["d_m3"].notna() & (df["recv"] >= MIN_RECEIVABLES) & df["max_rise"].notna()
    return df[ok].reset_index(drop=True)


def _split(df, rng):
    lo, hi = (pd.Period(x, "M").ordinal for x in rng)
    return df[(df["t"] >= lo) & (df["t"] <= hi)]


def fit_predict(train, test, feats, y_col="y"):
    import lightgbm as lgb
    p = np.zeros(len(test))
    for s in SEEDS:
        m = lgb.LGBMClassifier(random_state=s, **LGB).fit(train[feats], train[y_col])
        p += m.predict_proba(test[feats])[:, 1] / len(SEEDS)
    return p


def gini(y, p, w=None):
    from sklearn.metrics import roc_auc_score
    return 2 * roc_auc_score(y, p, sample_weight=w) - 1


def ks(y, p):
    from sklearn.metrics import roc_curve
    f, t, _ = roc_curve(y, p)
    return float(np.max(t - f))


def score(df, threshold=RISE, a_feats=A_FEATURES, b_feats=B_FEATURES, boot=N_BOOT):
    from sklearn.metrics import average_precision_score
    df = df.assign(y=(df["max_rise"] >= threshold).astype(int))
    tr, te = _split(df, TRAIN), _split(df, TEST)
    pa, pb = fit_predict(tr, te, a_feats), fit_predict(tr, te, b_feats)
    y = te["y"].to_numpy()
    out = dict(threshold=threshold, n_train=len(tr), n_test=len(te), funds_test=int(te["fund"].nunique()),
               event_rate_train=float(tr["y"].mean()), event_rate_test=float(y.mean()),
               gini_a=gini(y, pa), gini_b=gini(y, pb), ks_a=ks(y, pa), ks_b=ks(y, pb),
               prauc_a=float(average_precision_score(y, pa)), prauc_b=float(average_precision_score(y, pb)))
    out["lift"] = out["gini_b"] - out["gini_a"]
    if boot:
        rng = np.random.default_rng(0)
        codes, uniq = pd.factorize(te["fund"])
        lifts = []
        for _ in range(boot):
            w = np.bincount(rng.integers(0, len(uniq), len(uniq)), minlength=len(uniq))[codes]
            if y[w > 0].min() == y[w > 0].max():
                continue
            lifts.append(gini(y, pb, w) - gini(y, pa, w))
        out["lift_ci95"] = [float(np.percentile(lifts, 2.5)), float(np.percentile(lifts, 97.5))]
    years = pd.PeriodIndex.from_ordinals(te["t"].to_numpy(), freq="M").year
    out["lift_by_year"] = {int(yr): gini(y[years == yr], pb[years == yr]) - gini(y[years == yr], pa[years == yr])
                           for yr in sorted(set(years)) if 0 < y[years == yr].mean() < 1}
    return out


def main():
    ag, ed = load()
    panel = build_panel(ag, ed)
    panel.to_pickle("data/fidc_panel.pkl")
    res = {"registered": score(panel)}
    r = res["registered"]
    r["pass"] = bool(r["lift"] >= 0.02 and r["lift_ci95"][0] > 0)
    tr_ed = ed[(ed["month"] >= TRAIN[0]) & (ed["month"] <= TRAIN[1])]
    top5 = tr_ed.groupby("cedente")["fund"].nunique().nlargest(5).index.tolist()
    res["secondary"] = {
        "threshold_0.03": score(panel, 0.03, boot=0),
        "threshold_0.10": score(panel, 0.10, boot=0),
        "without_top5_cedentes": score(build_panel(ag, ed, drop_cedentes=top5), boot=0),
        "top5_cedentes_funds_in_train": tr_ed.groupby("cedente")["fund"].nunique().nlargest(5).tolist(),
    }
    Path("data/fidc_result.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
