"""Independent checks for public-information dates, identity, measurement, queues, uncertainty and replay."""

from covenants import *
from metrics_slack import names, VARIANTS
from learning import packing, standardize, compute, split
from evaluation import draws
from scipy.special import logit, expit
from scipy.stats import rankdata
from threadpoolctl import threadpool_limits
import json


def dates():
    x, c, z, f = panel()
    _, e = load_rules()
    regs = e[e.kind.eq("regulation")].sort_values(["id", "fund"])
    p = json.loads(Path("extra/protocol_check.json").read_text())[0]
    s = "\n".join(
        "|".join(
            [
                r.fund,
                str(r.id),
                r.filed.strftime("%Y-%m-%d %H:%M:%S"),
                r.reference.strftime("%Y-%m-%d") if pd.notna(r.reference) else "",
                str(int(r.version)) if pd.notna(r.version) else "",
            ]
        )
        for r in regs.itertuples()
    )
    assert (
        len(regs) == p["n"]
        and hashlib.md5(s.encode()).hexdigest() == p["joined_filing_digest"]
    )
    print("Public protocol keys agree with the current SILO extract.", len(regs))
    assert len(set(f.id)) == len(f) and set(f.id) <= set(regs.id)
    for m in ["2021-05", "2022-08", "2023-05", "2024-05", "2025-06", "2026-03"]:
        y, _, a, _ = panel(cut=m)
        cols = (
            KEY
            + LOCAL
            + [
                "rule_id",
                "wide_slack",
                "wide_floor",
                "scoreable",
                "manager",
                "custodian",
                "auditor",
                "agency",
                "administrator",
                "xml",
            ]
        )
        pd.testing.assert_frame_equal(
            y[cols], x.loc[x.month.le(m), cols], check_exact=True, check_dtype=False
        )
        assert [r for r in sample() if r["filed"][:7] <= m] == sample(min(m, "2026-02"))
    print(
        "All candidate predictors, role identifiers and document sampling invariant to truncation at six dates."
    )
    groups = {}
    for r in e[
        e.kind.isin(["regulation", "amendment", "annex", "reorg", "change_admin"])
    ].itertuples():
        groups.setdefault(r.fund, []).append(r)
    for row in z[z.eligible_wide].itertuples():
        assert (
            row.filed < row.start
            and row.reference < row.start
            and row.report_filed <= row.decision
        )
        assert pd.isna(row.effective_override) or row.effective_override < row.start
        assert row.pl * min(row.sub_pl, row.senior_pl) >= 0.01 and row.valid
        assert (
            pd.Timedelta(days=0)
            <= row.filed.normalize() - row.reference
            <= pd.Timedelta(days=90)
            or row.reference > row.filed
        )
        docs = [k for k in groups[row.fund] if k.filed <= row.decision]
        latest = max(
            (k for k in docs if k.kind == "regulation" and k.filed <= row.end),
            key=lambda a: (a.filed, a.version, a.id),
        )
        assert latest.id == row.id
        assert not any(
            row.end < k.filed and (pd.isna(k.reference) or k.reference <= row.end)
            for k in docs
        )
        assert not any(
            row.filed < k.filed <= row.end and k.kind != "regulation" for k in docs
        )
        if row.kind == "sub_min":
            margin = row.sub_pl - row.threshold
        elif row.kind == "pl_senior_min":
            margin = 1 / row.threshold - row.senior_pl
        else:
            margin = row.threshold - row.senior_pl
        assert np.isclose(row.slack, margin, rtol=0, atol=2e-14)
        if row.eligible:
            assert row.strict and abs(row.slack_pp - 100 * margin) < 1e-9
    assert x.slack.notna().sum() == z.eligible.sum()
    for v in VARIANTS:
        b = mask(x, v)
        pd.testing.assert_frame_equal(
            b.drop(columns=CONTRACT), x.drop(columns=CONTRACT), check_exact=True
        )
        if v == "base":
            assert b[CONTRACT].isna().all().all()
        if v == "slack":
            assert b[[a for a in CONTRACT if a != "slack"]].isna().all().all()
    print(
        "Latest versions, overrides, both tranches, all three denominator formulas, amendments and isolated feature changes passed."
    )
    return label(x), c


def test():
    x, c = dates()
    tr, te = split(x)
    q = read(OUT / "queues_all.csv")
    pd.testing.assert_frame_equal(
        q[KEY + ["xml", "y", "slack"]],
        x.loc[te, KEY + ["xml", "y", "slack"]].reset_index(drop=True),
    )
    assert len(q) == 4349 and q.y.count() == 4267 and q.y.sum() == 998
    graph, _ = make_graph(x, nodes(x, c))
    spec = json.loads((OUT / "models.json").read_text())
    folds = read(OUT / "folds.csv")
    oof = read(OUT / "oof.csv")
    for r in folds.itertuples():
        assert pd.Period(r.train_last) + 8 < pd.Period(r.first_decision)
    assert len(folds) == 5 * len(VARIANTS)
    for v in VARIANTS:
        a = oof[oof.variant.eq(v)]
        assert set(a.xml) == set(x.loc[tr][x.month.iloc[tr].ge("2022-04").values].xml)
        assert a.xml.is_unique and set(a.xml).isdisjoint(q.xml)
        t = mask(x, v)
        params = spec["weights"][v]
        stand, _ = standardize(t, None, params["params"])
        pck = packing(stand, graph, te, params["names"])
        pred = expit(
            compute(
                np.array(params["weights"]),
                pck,
                stand.shape[1],
                params["hidden"],
                logit(q["A_" + v].values),
            )
        )
        assert np.allclose(pred, q["C_" + v].values, rtol=0, atol=2e-12)
    print(
        "Verified identical folds and no overlap. Replayed every neural variant from its weights."
    )
    mo = read(OUT / "monthly.csv").set_index(["scope", "model", "variant", "month"])
    sm = read(OUT / "summary.csv").set_index(["scope", "model", "variant"])
    n = 0
    for scope in ["all", "covered"]:
        d = read(OUT / ("queues_" + scope + ".csv"))
        if scope == "covered":
            assert set(d.xml) == set(q[q.slack.notna()].xml)
        for name in names:
            k, v = name.split("_")
            sel = d.y.notna()
            y = d.y[sel].eq(1)
            r = rankdata(d[name][sel])
            nw, nl = y.sum(), (~y).sum()
            g = 2 * (r[y].sum() - nw * (nw + 1) / 2) / (nw * nl) - 1
            assert abs(g - sm.loc[(scope, k, v), "gini"]) < 1e-12
            hits = 0
            for m, sub in d.groupby("month"):
                cap = (len(sub) + 9) // 10
                ids = sorted(
                    sub.index, key=lambda i: (-d.at[i, name], d.at[i, "fund"])
                )[:cap]
                got = int(d.y.loc[ids].eq(1).sum())
                assert set(ids) == set(sub.index[sub["alert_" + name].eq(1)])
                assert (
                    mo.at[(scope, k, v, m), "hits"] == got
                    and mo.at[(scope, k, v, m), "alerts"] == cap
                )
                hits += got
                n += 1
            assert hits == sm.loc[(scope, k, v), "hits"]
    print("Independent rank-sum Gini and exact monthly queues", n)
    print("PASS")


if __name__ == "__main__":
    with threadpool_limits(limits=1, user_api="blas"):
        test()
