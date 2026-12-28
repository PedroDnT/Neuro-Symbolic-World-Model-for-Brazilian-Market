"""Independent checks on versions, as-of predictors, rankings and neural inference. No IO beyond local data."""

import numpy as np, pandas as pd, json
from pathlib import Path
from scipy.special import expit, logit
from scipy.stats import rankdata
from scipy.sparse import csr_matrix
from design import *
from learning import split, packing, compute, standardize
from schedule import choose
from evaluation import MODELS
from threadpoolctl import threadpool_limits


def test_derivative():
    r = np.random.default_rng(23)
    n, m, p, h = 12, 15, 5, 3
    X = []
    for _ in range(2):
        g = csr_matrix(r.uniform(size=(n, m)) * (r.uniform(size=(n, m)) < 0.25))
        X.append((r.normal(size=(m, p)), g, g.T.tocsr(), r.normal(size=(n, 3))))
    w = r.normal(size=2 * ((p + 2) * h + 3)) * 0.13
    opts = (X, p, h, r.normal(size=n), r.integers(2, size=n))
    exact = compute(w, *opts)[1]
    eps = 1e-6
    diff = np.array(
        [
            (compute(w + v, *opts)[0] - compute(w - v, *opts)[0]) / (2 * eps)
            for v in np.eye(len(w)) * eps
        ]
    )
    err = np.max(np.abs(exact - diff))
    assert err < 1e-7
    print("Derivative test on numerical inputs, maximum difference", err)


def check():
    test_derivative()
    plan = choose()
    a = read("inputs/xml_audit.csv")
    assert (
        len(a) == len(plan) == 13979 and a.xml.is_unique and set(plan.xml) == set(a.xml)
    )
    assert not a.status.isin(["different_hash", "missing"]).any()
    old = read("inputs/previous_hashes.csv")
    tested = old.merge(a, on="xml", validate="1:1")
    assert tested.sha256_x.eq(tested.sha256_y).all()
    print(
        "Versions",
        len(a),
        "matched prior hashes",
        len(tested),
        "status",
        a.status.value_counts().to_dict(),
    )
    assert set(Path("old_ids.txt").read_text().split()) <= set(
        Path("candidates.txt").read_text().split()
    )
    import hashlib

    assert {
        k
        for k in Path("candidates.txt").read_text().split()
        if hashlib.sha256(("fidc-v1-" + k).encode()).digest()[0] <= 122
    } == set(Path("old_ids.txt").read_text().split())
    d, ced, z = assemble()
    assert set(d.xml) == set(a[a.status == "ok"].xml)
    assert d.filed.le(d.decision).all()
    assert z.filed.lt(z.start).all() and z.reference.lt(z.start).all()
    assert (z.effective_override.isna() | z.effective_override.lt(z.start)).all()
    assert (z.amended.isna() | z.amended.le(z.filed)).all()
    pred = (
        KEY
        + LOCAL
        + [
            "manager",
            "administrator",
            "auditor",
            "custodian",
            "agency",
            "scoreable",
            "xml",
            "id",
        ]
    )
    for m in ["2021-04", "2022-10", "2023-05", "2024-06", "2025-03", "2026-03"]:
        f, c0, z0 = assemble(cut=m)
        pd.testing.assert_frame_equal(
            f[pred], d.loc[d.month.le(m), pred], check_dtype=False, check_exact=True
        )
        assert set(z0.xml) == set(z.loc[z.month.le(m), "xml"])
    print(
        "Six date truncations invariant. Cutoffs verified for filings, applicable rules and amendments."
    )
    x = label(d)
    tr, te = split(x)
    index = d.set_index(["fund", "t"]).d.to_dict()
    for row in x.iloc[np.r_[tr, te]].itertuples():
        obs = [index.get((row.fund, row.t + k), np.nan) for k in range(2, 8)]
        vals = [q for q in obs if np.isfinite(q)]
        assert len(vals) == row.known
        assert (len(vals) < 3 and pd.isna(row.y)) or (
            len(vals) >= 3 and row.y == int(max(vals) - row.d >= 0.05)
        )
    folds = read("results/folds.csv")
    assert len(folds) == 5
    for f in folds.itertuples():
        assert (
            pd.Period(f.train_last) + 8
            <= pd.Period(f.label_available)
            < pd.Period(f.first_decision)
        )
    oo = read("results/oof.csv")
    assert (
        set(oo.xml) == set(x.iloc[tr].query('month>="2022-04"').xml)
        and oo.xml.is_unique
    )
    assert set(oo.xml).isdisjoint(x.iloc[te].xml)
    print(
        "Training and test labels reconstructed independently. Verified OOF chronology and cohort membership.",
        len(oo),
    )
    q = read("results/queues.csv")
    s = read("results/summary.csv").set_index("model")
    mo = read("results/monthly.csv").set_index(["model", "month"])
    pd.testing.assert_frame_equal(
        q[KEY + ["y", "xml"]], x.loc[te, KEY + ["y", "xml"]].reset_index(drop=True)
    )
    assert not q.duplicated(KEY).any()
    for name in MODELS:
        r = q[q.y.notna()]
        pos = r.y.eq(1)
        n1, n0 = pos.sum(), (~pos).sum()
        gi = 2 * (rankdata(r[name])[pos].sum() - n1 * (n1 + 1) / 2) / (n1 * n0) - 1
        assert abs(gi - s.loc[name, "gini"]) < 1e-12
        nt = ht = 0
        for m, g in q.groupby("month"):
            target = (len(g) + 9) // 10
            ids = sorted(g.index, key=lambda j: (-q.loc[j, name], q.loc[j, "fund"]))[
                :target
            ]
            assert set(ids) == set(g.index[g["alert_" + name].eq(1)])
            got = int(q.loc[ids, "y"].eq(1).sum())
            assert (
                got == mo.loc[(name, m), "hits"]
                and target == mo.loc[(name, m), "alerts"]
            )
            nt += target
            ht += got
        assert (ht, nt) == (s.loc[name, "hits"], s.loc[name, "alerts"])
    print(
        len(MODELS),
        "models including controls, independent pooled Gini and",
        len(mo),
        "month-model queues checked.",
    )
    links = nodes(x, ced)
    G, coverage = make_graph(x, links)
    for rel, (a, count, mass) in G.items():
        i, j = a.nonzero()
        assert not np.any(i == j) and (x.month.values[i] == x.month.values[j]).all()
        assert (x.filed.values[j] <= x.decision.values[i]).all()
        assert np.allclose(a.sum(axis=1).A1, (count > 0).astype(float))
    spec = json.loads(Path("results/models.json").read_text())
    w = spec["weights"]["C"]
    Z, _ = standardize(x, None, w["params"])
    pack = packing(Z, G, te, w["names"])
    base = q.A.to_numpy()
    replay = expit(
        compute(
            np.asarray(w["weights"]),
            pack,
            Z.shape[1],
            w["hidden"],
            logit(base.clip(1e-8, 1 - 1e-8)),
        )
    )
    assert np.allclose(replay, q.C, atol=1e-12, rtol=0)
    iso = sum(G[k][1][te] for k in w["names"]) == 0
    assert np.array_equal(q.C[iso], q.A[iso])
    rel = read("results/ontology_coverage.csv")
    assert rel.tipo.eq("Neuro").sum() == 44 and rel.tipo.eq("Extensão").sum() == 2
    print(
        "Same-month graph validated. Replayed C from saved parameters. Isolated rows",
        iso.sum(),
    )
    print("PASS")


if __name__ == "__main__":
    with threadpool_limits(limits=1, user_api="blas"):
        check()
