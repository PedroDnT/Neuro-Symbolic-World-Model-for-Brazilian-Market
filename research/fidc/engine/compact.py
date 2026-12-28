"""Exploratory A10 controls, defined after inspecting the primary comparison."""

from covenants import *
from learning import tree, split
from evaluation import predict_queue, draws, stats
from threadpoolctl import threadpool_limits


def run():
    x, c, z, f = panel()
    x = label(x)
    tr, te = split(x)
    d = read(OUT / "scores.csv")[
        KEY + ["xml", "slack", "y", "A10_base", "A10_slack"]
    ].copy()
    x["available"] = x.slack.notna().astype(float)
    x["protection_covered"] = x.slack + x.floor
    for name, fields in [
        ("flag", ["available"]),
        ("floor", ["floor"]),
        ("subord", ["subordination_share"]),
        ("observable", ["protection_covered"]),
    ]:
        _, d["A10_" + name] = tree(x, tr, te, BASE + fields)
    d.to_csv(OUT / "compact_scores.csv", index=False, float_format="%.17g")
    rows = []
    for scope, g in [
        ("all", d),
        ("covered", d[d.slack.notna()].reset_index(drop=True)),
    ]:
        ids, keys = pd.factorize(g.fund, sort=True)
        n = len(keys)
        rng = np.random.default_rng(0)
        w = np.array(
            [np.ones(n, dtype=int)]
            + [np.bincount(rng.integers(0, n, n), minlength=n) for _ in range(1000)],
            dtype=np.int16,
        )
        act = draws(g, "A10_slack", ids, w)
        for k in ["base", "flag", "floor", "subord", "observable", "slack"]:
            p = "A10_" + k
            ref = draws(g, p, ids, w)
            perf = stats(g, p, predict_queue(g, p))
            assert np.isclose(perf["gini"], ref[0][0]) and perf["hits"] == ref[1][0]
            result = dict(scope=scope, ref=k, **perf)
            for i, q in enumerate(["gini", "hits"]):
                change = act[i] - ref[i]
                result["slack_minus_" + q] = change[0]
                result[q + "_lo"], result[q + "_hi"] = np.nanpercentile(
                    change[1:], [2.5, 97.5]
                )
            rows.append(result)
    r = pd.DataFrame(rows)
    r.to_csv(OUT / "compact_posthoc.csv", index=False)
    print(
        r[
            [
                "scope",
                "ref",
                "gini",
                "hits",
                "slack_minus_gini",
                "gini_lo",
                "gini_hi",
                "slack_minus_hits",
                "hits_lo",
                "hits_hi",
            ]
        ]
        .round(5)
        .to_string(index=False)
    )


if __name__ == "__main__":
    with threadpool_limits(limits=1, user_api="blas"):
        run()
