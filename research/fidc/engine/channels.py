"""Post-hoc diagnostics. Fixed-weight masks first, then a separate exploratory retraining check."""

from design import *
from learning import compute, packing, split, standardize, gini
from evaluation import stats, predict_queue
from scipy.special import logit, expit
from threadpoolctl import threadpool_limits
import json


def main():
    d, ced, z = assemble()
    x = label(d)
    G, _ = make_graph(x, nodes(x, ced))
    tr, te = split(x)
    q = read("results/queues.csv")
    assert np.array_equal(x.loc[te, "xml"], q.xml)
    off = logit(q.A.values)
    spec = json.loads(Path("results/models.json").read_text())["weights"]["C"]
    names = spec["names"]
    h = spec["hidden"]
    weights = np.asarray(spec["weights"]).reshape(len(names), -1)
    Z, _ = standardize(x, None, spec["params"])
    pack = packing(Z, G, te, names)
    contributions = {}
    for name, w, features in zip(names, weights, pack):
        contributions[name] = compute(w, [features], Z.shape[1], h, np.zeros(len(q)))
    terms = pd.DataFrame(contributions)
    pd.concat([q[KEY + ["xml"]], terms], axis=1).to_csv(
        "results/messages.csv", index=False, float_format="%.17g"
    )
    replay = off + terms.sum(axis=1).to_numpy()
    assert np.allclose(expit(replay), q.C, atol=2e-12, rtol=0)
    drops = []
    for name in names:
        delta = terms[name]
        key = "mask_" + name
        q[key] = expit(replay - delta.values)
        keep = delta == 0
        q.loc[keep, key] = q.loc[keep, "C"]
        fifo = predict_queue(q, key)
        r = stats(q, key, fifo)
        drops.append(
            dict(
                masked=name,
                mean_abs_logit=delta.abs().mean(),
                nonzero=int((delta != 0).sum()),
                gini=r["gini"],
                hits=r["hits"],
                changed=int((fifo & ~q.alert_C.astype(bool)).sum()),
                gini_change=r["gini"] - gini(q.y, q.C),
                hits_change=r["hits"] - int((q.y * q.alert_C).sum()),
            )
        )
    df = pd.DataFrame(drops)
    df.to_csv("results/channel_mask.csv", index=False)
    print(df.round(5).to_string(index=False))
    yrs = []
    for k in ["A10", "A", "B", "C"]:
        for m, r in q.groupby(q.month.str[:4]):
            row = stats(r, k, r["alert_" + k].to_numpy(bool))
            yrs.append(dict(year=m, model=k, **row))
    res = pd.DataFrame(yrs)
    res.to_csv("results/yearly.csv", index=False)
    print(
        res[["year", "model", "n", "events", "hits", "gini"]]
        .round(5)
        .to_string(index=False)
    )
    diagnostic = []
    oof = read("results/oof.csv")
    sel = x.index[x.xml.isin(oof.xml)]
    assert np.array_equal(x.loc[sel, "xml"], oof.xml)
    pred = expit(
        compute(
            weights.reshape(-1),
            packing(Z, G, sel, names),
            Z.shape[1],
            h,
            logit(oof.score.values),
        )
    )
    diagnostic.append(
        dict(
            stage="fitted_residual",
            n=len(sel),
            base_gini=gini(oof.y, oof.score),
            final_gini=gini(oof.y, pred),
        )
    )
    diagnostic.append(
        dict(
            stage="test", n=len(te), base_gini=gini(q.y, q.A), final_gini=gini(q.y, q.C)
        )
    )
    a = pd.DataFrame(diagnostic)
    a.to_csv("results/fit_gap.csv", index=False)
    print(a.round(5).to_string(index=False))
    # This diagnostic was added after seeing the main results. Do not select a new primary model.
    from learning import neural, tree, fixed

    g = {k: v for k, v in G.items() if k != "administrator"}
    frame, extra = fixed(x, g)
    _, q["B_no_admin_role"] = tree(frame, tr, te, LOCAL + extra)
    q["C_no_admin_role"], extra = neural(
        x, g, sel.to_numpy(), oof.score.to_numpy(), te, q.A.to_numpy()
    )
    out = []
    ccols = KEY + ["xml", "y"]
    for name in ["B_no_admin_role", "C_no_admin_role"]:
        flag = predict_queue(q, name)
        q["alert_" + name] = flag.astype(int)
        ccols.extend([name, "alert_" + name])
        out.append(dict(model=name, **stats(q, name, flag)))
    q[ccols].to_csv("results/posthoc_queues.csv", index=False, float_format="%.17g")
    pd.DataFrame(out).to_csv("results/posthoc_no_admin.csv", index=False)
    print(pd.DataFrame(out).round(5).to_string(index=False))


if __name__ == "__main__":
    with threadpool_limits(limits=1, user_api="blas"):
        main()
