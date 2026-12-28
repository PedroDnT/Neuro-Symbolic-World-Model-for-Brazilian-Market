"""Paired resampling with replacement at the fund level. Monthly queues are rebuilt before any label filter."""

import numpy as np, pandas as pd
from pathlib import Path
from sklearn.metrics import roc_auc_score
from learning import gini
from design import read
from threadpoolctl import threadpool_limits

MODELS = [
    "A",
    "B",
    "C",
    "A10",
    "A_no_contract",
    "B_cedente",
    "C_cedente",
    "B_without_cedente",
    "C_without_cedente",
    "B_without_administrator",
    "C_without_administrator",
    "B_topology",
    "C_topology",
    "B_no_contract",
    "C_no_contract",
]
COMPS = [
    ("B", "A"),
    ("C", "A"),
    ("C", "B"),
    ("A", "A10"),
    ("A", "A_no_contract"),
    ("B", "B_cedente"),
    ("C", "C_cedente"),
    ("B_cedente", "A"),
    ("C_cedente", "A"),
    ("B_without_cedente", "A"),
    ("C_without_cedente", "A"),
    ("B_without_administrator", "A"),
    ("C_without_administrator", "A"),
    ("B", "B_topology"),
    ("C", "C_topology"),
    ("B_topology", "A"),
    ("C_topology", "A"),
    ("B", "B_no_contract"),
    ("C", "C_no_contract"),
    ("B_no_contract", "A_no_contract"),
    ("C_no_contract", "A_no_contract"),
]
OUT = Path("results")


def predict_queue(d, model, frac=0.1):
    q = np.zeros(len(d), bool)
    assert np.isfinite(d[model]).all()
    for _, g in d.groupby("month"):
        order = g.sort_values([model, "fund"], ascending=[False, True]).index
        q[order[: int(np.ceil(frac * len(g)))]] = True
    return q


def stats(d, p, q):
    seen = d.y.notna().values
    pos = d.y.eq(1).values
    hit = int((pos & q).sum())
    return dict(
        n=len(d),
        funds=d.fund.nunique(),
        known=int(seen.sum()),
        events=int(pos.sum()),
        alerts=int(q.sum()),
        unknown_selected=int((q & ~seen).sum()),
        hits=hit,
        recall=hit / max(1, int(pos.sum())),
        precision_known=hit / max(1, int((q & seen).sum())),
        gini=gini(d.y.values, d[p].values),
    )


def weighted(y, p, w):
    order = np.argsort(p, kind="stable")
    yy = y[order]
    first = np.r_[0, np.flatnonzero(np.diff(p[order])) + 1]
    weight = w[order].astype(float)
    pos = np.add.reduceat(yy * weight, first)
    neg = np.add.reduceat((1 - yy) * weight, first)
    denom = pos.sum() * neg.sum()
    return np.dot(pos, 2 * np.cumsum(neg) - neg) / denom - 1 if denom else np.nan


def draws(d, model, ids, w):
    known = d.y.notna().values
    y = d.y.fillna(0).to_numpy(int)
    p = d[model].values
    order = np.argsort(p[known], kind="stable")
    first = np.r_[0, np.flatnonzero(np.diff(p[known][order])) + 1]
    ys = y[known][order]
    labels = ids[known][order]
    g = np.empty(len(w))
    for j, ww in enumerate(w):
        u = ww[labels].astype(float)
        pos = np.add.reduceat(ys * u, first)
        neg = np.add.reduceat((1 - ys) * u, first)
        denominator = pos.sum() * neg.sum()
        g[j] = (
            np.dot(pos, 2 * np.cumsum(neg) - neg) / denominator - 1
            if denominator
            else np.nan
        )
    h = np.zeros(len(w), np.int64)
    for _, grp in d.groupby("month"):
        ix = grp.index.to_numpy()
        ix = ix[np.lexsort((ids[ix], -p[ix]))]
        weights = w[:, ids[ix]]
        k = (weights.sum(axis=1) + 9) // 10
        c = weights.cumsum(axis=1, dtype=np.int32)
        hits = (weights * y[ix]).cumsum(axis=1, dtype=np.int32)
        cut = (c >= k[:, None]).argmax(1)
        ind = (np.arange(len(w)), cut)
        h += hits[ind] - (c[ind] - k) * y[ix[cut]]
    return g, h


def evaluate(d, nboot=1000):
    ids, keys = pd.factorize(d.fund, sort=True)
    count = len(keys)
    rng = np.random.default_rng(0)
    w = np.array(
        [np.ones(count, dtype=int)]
        + [
            np.bincount(rng.integers(0, count, count), minlength=count)
            for _ in range(nboot)
        ],
        dtype=np.int16,
    )
    month = []
    stats_all = []
    pairs = []
    roll = {}
    qs = {}
    for p in MODELS:
        q = predict_queue(d, p)
        qs[p] = q
        row = stats(d, p, q)
        roll[p] = draws(d, p, ids, w)
        assert abs(row["gini"] - roll[p][0][0]) < 1e-10 and row["hits"] == roll[p][1][0]
        stats_all.append(dict(model=p, **row))
        for m, u in d.groupby("month"):
            month.append(dict(model=p, month=m, **stats(u, p, q[u.index])))
    mo = pd.DataFrame(month)
    s = pd.DataFrame(stats_all)
    for p, ref in COMPS:
        a, b = roll[p], roll[ref]
        change = mo[mo.model == p].hits.values - mo[mo.model == ref].hits.values
        inc = qs[p] & ~qs[ref]
        out = qs[ref] & ~qs[p]
        row = dict(
            model=p,
            ref=ref,
            changed=int(inc.sum()),
            new_hits=int(d.y[inc].sum()),
            lost_hits=int(d.y[out].sum()),
            wins=int((change > 0).sum()),
            ties=int((change == 0).sum()),
            losses=int((change < 0).sum()),
        )
        for label, i in [("gini", 0), ("hits", 1)]:
            q = a[i] - b[i]
            row[label] = q[0]
            row[label + "_lo"], row[label + "_hi"] = np.nanpercentile(
                q[1:], [2.5, 97.5]
            )
        assert row["new_hits"] - row["lost_hits"] == row["hits"] == change.sum()
        pairs.append(row)
    for p in MODELS:
        d["alert_" + p] = qs[p].astype(int)
    old = set(Path("old_ids.txt").read_text().split())
    assert len(old) == 101
    subs = []
    for k, subset in [("previous", d.fund.isin(old)), ("added", ~d.fund.isin(old))]:
        for p in ["A", "B", "C"]:
            subs.append(dict(subset=k, model=p, **stats(d[subset], p, qs[p][subset])))
    pd.DataFrame(subs).to_csv(OUT / "subsets.csv", index=False)
    d.to_csv(OUT / "queues.csv", index=False, float_format="%.17g")
    s.to_csv(OUT / "summary.csv", index=False)
    mo.to_csv(OUT / "monthly.csv", index=False)
    pd.DataFrame(pairs).to_csv(OUT / "paired.csv", index=False)
    mo.to_csv(
        "FIDC_Ontologia_Mensal.csv",
        index=False,
        encoding="utf-8-sig",
        sep=";",
        decimal=",",
        float_format="%.7f",
    )
    print(
        s[["model", "n", "events", "alerts", "hits", "gini"]].to_string(index=False),
        flush=True,
    )
    print(pd.DataFrame(pairs).to_string(index=False))


if __name__ == "__main__":
    with threadpool_limits(limits=1, user_api="blas"):
        evaluate(read(OUT / "scores.csv"))
