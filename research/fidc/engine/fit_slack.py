"""Paired, temporal ablations, same cohorts and fixed hyperparameters."""

from covenants import *
from learning import tree, split, cross_fit, fixed, neural, gini, LGB, SEEDS
from threadpoolctl import threadpool_limits
import json, time

VARIANTS = ("base", "slack", "coverage", "floor", "both", "full", "wide")


def fit(x, G, tr, te, variant):
    d = mask(x, variant)
    model = {}
    scores = {}
    stats = []
    _, a = tree(d, tr, te, LOCAL)
    idx, prob, folds = cross_fit(d, tr)
    oof = d.loc[idx, KEY + ["xml", "y"]].assign(score=prob)
    xb, ex = fixed(d, G)
    _, b = tree(xb, tr, te, LOCAL + ex)
    c, model = neural(d, G, idx, prob, te, a)
    for k, p in [("A", a), ("B", b), ("C", c)]:
        scores[k + "_" + variant] = p
        assert np.isfinite(p).all()
    if variant in ("base", "slack"):
        _, scores["A10_" + variant] = tree(d, tr, te, BASE + ["slack"])
    return scores, model, folds.assign(variant=variant), oof.assign(variant=variant)


def main():
    t = time.monotonic()
    x, ced, z, f = panel()
    x = label(x)
    tr, te = split(x)
    links = nodes(x, ced)
    G, cov = make_graph(x, links)
    cov.to_csv(OUT / "graph.csv", index=False)
    scores = x.loc[
        te,
        KEY
        + ["xml", "decision", "y", "known", "rule_id", "floor", "slack", "wide_slack"],
    ].reset_index(drop=True)
    weights = {}
    folds = []
    oof = []
    for variant in VARIANTS:
        s, model, k, r = fit(x, G, tr, te, variant)
        for name, p in s.items():
            scores[name] = p
        weights[variant] = model
        folds.append(k)
        oof.append(r)
        print(
            variant,
            "A/B/C",
            [(round(gini(scores.y, p), 5), j) for j, p in s.items()],
            model["n_iter"],
            round(time.monotonic() - t, 1),
            flush=True,
        )
    scores.to_csv(OUT / "scores.csv", index=False, float_format="%.17g")
    pd.concat(folds).to_csv(OUT / "folds.csv", index=False)
    pd.concat(oof).to_csv(OUT / "oof.csv", index=False, float_format="%.17g")
    (OUT / "models.json").write_text(
        json.dumps(
            dict(weights=weights, lgb=LGB, local=LOCAL, peer=PEER, seeds=SEEDS),
            allow_nan=False,
        )
    )
    roll = []
    for stage, I in [("train", tr), ("test", te)]:
        p = x.loc[I]
        for kind, sel in [
            ("all", np.ones(len(p), bool)),
            ("strict", p.slack.notna()),
            ("wide", p.wide_slack.notna()),
            (
                "new",
                p.slack.notna() & ~p.fund.isin(Path("old_ids.txt").read_text().split()),
            ),
            ("negative", p.slack.lt(0)),
            ("near", p.slack.ge(0) & p.slack.lt(0.05)),
            ("far", p.slack.ge(0.05)),
        ]:
            a = p.loc[sel]
            roll.append(
                dict(
                    stage=stage,
                    kind=kind,
                    n=len(a),
                    funds=a.fund.nunique(),
                    known=a.y.count(),
                    events=int(a.y.sum()),
                    rate=a.y.mean(),
                    median_pp=a.slack.median() * 100 if a.slack.notna().any() else None,
                    protocols=a.rule_id.nunique(),
                )
            )
    pd.DataFrame(roll).to_csv(OUT / "coverage.csv", index=False)
    print(pd.DataFrame(roll).round(4).to_string(index=False))


if __name__ == "__main__":
    with threadpool_limits(limits=1, user_api="blas"):
        main()
