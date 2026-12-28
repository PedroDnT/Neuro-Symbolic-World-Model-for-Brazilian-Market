"""Comparable local, fixed-pooling, and typed neural message models."""

from design import *
from scipy.optimize import minimize
from scipy.special import expit, logit
from sklearn.metrics import roc_auc_score
from lightgbm import LGBMClassifier
from threadpoolctl import threadpool_limits
import warnings, json
from time import monotonic

SEEDS = (0, 1, 2)
LGB = dict(
    n_estimators=120,
    learning_rate=0.035,
    num_leaves=12,
    min_child_samples=100,
    subsample=0.8,
    subsample_freq=1,
    colsample_bytree=1.0,
    reg_lambda=5.0,
    verbosity=-1,
    deterministic=True,
    force_col_wise=True,
    n_jobs=2,
)


def gini(y, s):
    ok = np.isfinite(y)
    return (
        float(2 * roc_auc_score(np.asarray(y)[ok], np.asarray(s)[ok]) - 1)
        if len(np.unique(np.asarray(y)[ok])) == 2
        else np.nan
    )


def tree(x, train_idx, test_idx, cols, imp=None):
    # Remove columns which are entirely missing or constant in this training window.
    fields = [c for c in cols if x.iloc[train_idx][c].nunique(dropna=False) > 1]
    assert not set(fields) & {
        "y",
        "rise",
        "known",
        "month",
        "fund",
        "xml",
        "id",
        "filed",
        "decision",
        "version",
        "scoreable",
    }
    y = x.y.to_numpy()[train_idx]
    assert np.isfinite(y).all() and len(np.unique(y)) == 2
    tx = x.loc[train_idx, fields].astype(float)
    vx = x.loc[test_idx, fields].astype(float)
    fit = np.zeros(len(train_idx))
    score = np.zeros(len(test_idx))
    for seed in SEEDS:
        model = LGBMClassifier(**LGB, random_state=seed)
        model.fit(tx, y)
        fit += model.predict_proba(tx)[:, 1] / len(SEEDS)
        score += model.predict_proba(vx)[:, 1] / len(SEEDS)
        if imp is not None:
            for f, v in zip(fields, model.feature_importances_):
                imp.append(dict(seed=seed, feature=f, splits=v))
    return fit, score


def split(x):
    tr = np.flatnonzero(x.month.between(*TRAIN) & x.scoreable & x.y.notna())
    te = np.flatnonzero(x.month.between(*TEST) & x.scoreable)
    assert pd.Period(x.month.iloc[tr].max()) + 8 < pd.Period(x.month.iloc[te].min()) + 1
    assert x.month.iloc[te].nunique() == 27
    return tr, te


def cross_fit(x, tr):
    res = np.full(len(x), np.nan)
    folds = []
    for b in pd.period_range("2022-04", TRAIN[1], freq="M")[::3]:
        end = min(b + 2, pd.Period(TRAIN[1]))
        a = tr[x.month.iloc[tr].le(str(b - 8)).values]
        v = tr[x.month.iloc[tr].between(str(b), str(end)).values]
        assert (
            pd.Period(x.month.iloc[a].max()) + 8 < b + 1
            and not np.isfinite(res[v]).any()
        )
        _, res[v] = tree(x, a, v, LOCAL)
        folds.append(
            dict(
                train_last=x.month.iloc[a].max(),
                label_available=str(b),
                first_month=str(b),
                last_month=str(end),
                first_decision=str(b + 1),
                n_train=len(a),
                n_oof=len(v),
                gini=gini(x.y.iloc[v], res[v]),
            )
        )
    oof = np.flatnonzero(np.isfinite(res))
    assert np.array_equal(oof, tr[x.month.iloc[tr].ge("2022-04").values])
    return oof, res[oof], pd.DataFrame(folds)


def fixed(x, graphs):
    # B receives weighted means, reporting rates, neighbor counts and aggregate edge mass.
    raw = x[PEER].to_numpy(float)
    mask = np.isfinite(raw).astype(float)
    sums = np.nan_to_num(raw)
    f = {}
    for rel, (adj, count, mass) in graphs.items():
        f[rel + "_degree"] = count
        f[rel + "_mass"] = mass
        w = adj @ mask
        means = np.divide(adj @ sums, w, out=np.full_like(w, np.nan), where=w > 0)
        for j, v in enumerate(PEER):
            f[rel + "_" + v] = means[:, j]
            f[rel + "_known_" + v] = w[:, j].round(8)
    features = pd.DataFrame(f, index=x.index)
    return pd.concat([x, features], axis=1), list(features)


def standardize(x, idx, params=None):
    raw = x[PEER].to_numpy(float)
    # Scaling and imputation fitted only on the training-period nodes.
    if params is None:
        past = raw[idx]
        med = np.array(
            [
                np.median(c[np.isfinite(c)]) if np.isfinite(c).any() else 0.0
                for c in past.T
            ]
        )
        filled = np.where(np.isfinite(past), past, med)
        params = [
            med,
            filled.mean(0),
            np.maximum(filled.std(0), 1e-5),
            np.isfinite(past).mean(0),
        ]
    med, mean, sd, frac = map(np.asarray, params)
    z = (np.where(np.isfinite(raw), raw, med) - mean) / sd
    return np.column_stack(
        (z.clip(-5, 5), np.isfinite(raw).astype(float) - frac)
    ), params


def packing(stand, graphs, idx, names):
    ans = []
    for r in names:
        adj, count, mass = graphs[r]
        adj = adj[idx].tocsr()
        used = np.unique(adj.indices)
        m = adj[:, used].tocsr()
        t = m.T.tocsr()
        # Direct features vanish exactly for isolated nodes.
        b = np.column_stack((count[idx] > 0, np.log1p(count[idx]), np.log1p(mass[idx])))
        ans.append((stand[used], m, t, b))
    return ans


def compute(w, X, p, h, offset, y=None, penalty=0.002):
    scores = offset.copy()
    W = w.reshape(len(X), -1)
    caches = []
    for r, (nodes, adj, t, b) in enumerate(X):
        row = W[r]
        m = row[: p * h].reshape(p, h)
        u = row[p * h : p * h + h]
        v = row[p * h + h : p * h + 2 * h]
        z = np.tanh(nodes @ m + u)
        scores += adj @ (z @ v) + b @ row[-3:]
        if y is not None:
            caches.append((z, v))
    if y is None:
        return scores
    loss = (np.logaddexp(0, scores) - y * scores).mean() + 0.5 * penalty * (w @ w)
    d = (expit(scores) - y) / len(y)
    grad = []
    for (z, v), (nodes, adj, t, b) in zip(caches, X):
        a = t @ d
        dz = (a[:, None] * v) * (1 - z * z)
        grad.append(np.r_[(nodes.T @ dz).ravel(), dz.sum(axis=0), z.T @ a, b.T @ d])
    return loss, np.concatenate(grad) + penalty * w


def neural(x, G, oof, oof_score, te, base, h=8):
    names = [k for k, (mat, c, m) in G.items() if c[oof].sum() > 0]
    if not names:
        return base.copy(), dict(names=[], isolated=True)
    use = x.month.between(x.month.iloc[oof].min(), x.month.iloc[oof].max()).values
    Z, params = standardize(x, use)
    X = packing(Z, G, oof, names)
    p = Z.shape[1]
    y = x.y.iloc[oof].values
    offset = logit(np.clip(oof_score, 1e-8, 1 - 1e-8))
    # Independent, fixed initialization per role even when ablated.
    init = np.concatenate(
        [
            np.random.default_rng(23 + RELS.index(r)).normal(0, 0.09, (p + 2) * h + 3)
            for r in names
        ]
    )
    opt = minimize(
        compute,
        init,
        args=(X, p, h, offset, y),
        jac=True,
        method="L-BFGS-B",
        options=dict(ftol=1e-8, gtol=1e-5, maxiter=3000),
    )
    assert opt.success and np.isfinite(opt.fun), str(opt.message)
    out = compute(
        opt.x, packing(Z, G, te, names), p, h, logit(np.clip(base, 1e-8, 1 - 1e-8))
    )
    pred = expit(out)
    isolated = sum(G[n][1][te] for n in names) == 0
    pred[isolated] = base[isolated]
    return pred, dict(
        names=names,
        hidden=h,
        params=[q.tolist() for q in params],
        weights=opt.x.tolist(),
        n_iter=int(opt.nit),
        objective=float(opt.fun),
        status=str(opt.message),
    )


def main():
    import ontology

    ontology.schema()
    start = monotonic()
    x, ced, z = assemble()
    x = label(x)
    tr, te = split(x)
    links = nodes(x, ced)
    out = Path("results")
    out.mkdir(exist_ok=True)
    z.to_csv(out / "contracts.csv", index=False)
    links.to_csv(out / "edges.csv", index=False)
    G, cov = make_graph(x, links)
    cov.to_csv(out / "coverage.csv", index=False)
    print(cov.to_string(index=False), flush=True)
    weights = {}
    importance = []
    summary = []
    central = {}
    scores = (
        x.loc[
            te,
            ["fund", "month", "xml", "decision", "y", "known", "id", "floor", "slack"],
        ]
        .copy()
        .reset_index(drop=True)
    )
    for n, idx in [("train", tr), ("test", te)]:
        d = x.loc[idx]
        con = sum(graph[1][idx] for graph in G.values()) > 0
        summary.append(
            dict(
                stage=n,
                n=len(d),
                funds=d.fund.nunique(),
                months=d.month.nunique(),
                labeled=int(d.y.count()),
                events=int(d.y.sum()),
                with_slack=int(d.slack.notna().sum()),
                with_rating=int(d.rated_senior.fillna(0).gt(0).sum()),
                connected=int(con.sum()),
                with_slack_connected=int((d.slack.notna().values & con).sum()),
            )
        )
    for rel, (adj, degree, mass) in G.items():
        scores["n_" + rel] = degree[te]
    print(summary, flush=True)
    pd.DataFrame(summary).to_csv(out / "counts.csv", index=False)
    fit, scores["A"] = tree(x, tr, te, LOCAL, importance)
    oof, oof_probs, folds = cross_fit(x, tr)
    print("oof", len(oof), round(monotonic() - start, 1), flush=True)
    folds.to_csv(out / "folds.csv", index=False)
    x.loc[oof, KEY + ["xml", "y"]].assign(score=oof_probs).to_csv(
        out / "oof.csv", index=False, float_format="%.17g"
    )
    fits = [
        dict(
            model="A",
            gini_internal=gini(x.y.iloc[tr], fit),
            gini_oof=gini(x.y.iloc[oof], oof_probs),
            n_oof=len(oof),
        )
    ]
    pd.DataFrame(importance).to_csv(out / "feature_use_A.csv", index=False)
    pd.DataFrame(fits).to_csv(out / "train_diagnostic.csv", index=False)
    _, scores["A10"] = tree(x, tr, te, BASE)
    _, scores["A_no_contract"] = tree(
        x, tr, te, [v for v in LOCAL if v not in CONTRACT]
    )

    def compare(tag, graphs):
        xb, cols = fixed(x, graphs)
        imp = []
        _, scores["B" + tag] = tree(xb, tr, te, LOCAL + cols, imp)
        if tag == "":
            pd.DataFrame(imp).to_csv(out / "feature_use_B.csv", index=False)
        scores["C" + tag], weights["C" + tag] = neural(
            x, graphs, oof, oof_probs, te, scores.A.to_numpy()
        )
        print("finished", tag, len(graphs), round(monotonic() - start, 1), flush=True)

    compare("", G)
    compare("_cedente", {"cedente": G["cedente"]})
    for k in ["cedente", "administrator"]:
        leader, n_paths, total = most_connected(x, links, k)
        central[k] = dict(entity=leader, paths=n_paths, total=total)
        g, _ = make_graph(x, links, exclude=(k, leader))
        compare("_without_" + k, g)
    # Topology control keeps the exact same paths and freezes A.
    xb, cols = fixed(x, G)
    keep = [c for c in cols if c.endswith(("_degree", "_mass"))]
    _, scores["B_topology"] = tree(xb, tr, te, LOCAL + keep)
    xa = x.copy()
    xa[PEER] = 0.0
    scores["C_topology"], weights["C_topology"] = neural(
        xa, G, oof, oof_probs, te, scores.A.to_numpy()
    )
    # Direct contractual signals removed for the target and its neighbors.
    xa = x.copy()
    xa[CONTRACT] = np.nan
    xb, cols = fixed(xa, G)
    _, scores["B_no_contract"] = tree(
        xb,
        tr,
        te,
        [
            k
            for k in LOCAL + cols
            if k not in CONTRACT and not any(k.endswith("_" + c) for c in CONTRACT)
        ],
    )
    ii, probs, _ = cross_fit(xa, tr)
    assert np.array_equal(oof, ii)
    scores["C_no_contract"], weights["C_no_contract"] = neural(
        xa, G, oof, probs, te, scores.A_no_contract.to_numpy()
    )
    (out / "models.json").write_text(
        json.dumps(
            dict(
                weights=weights,
                major=central,
                features=LOCAL,
                peers=PEER,
                lgb=LGB,
                seeds=SEEDS,
            ),
            allow_nan=False,
            indent=1,
        )
    )
    scores.to_csv(out / "scores.csv", index=False, float_format="%.17g")
    print("done", round(monotonic() - start, 1), flush=True)


if __name__ == "__main__":
    with threadpool_limits(limits=1, user_api="blas"):
        main()
