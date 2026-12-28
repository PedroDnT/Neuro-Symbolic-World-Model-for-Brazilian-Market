"""Within-model comparisons of monthly queues. Bootstrap with identical draws across models."""

from fit_slack import VARIANTS, OUT
from design import read
from evaluation import draws, stats, predict_queue
from threadpoolctl import threadpool_limits
import numpy as np, pandas as pd

names = [k + "_" + v for k in ["A", "B", "C"] for v in VARIANTS] + [
    "A10_base",
    "A10_slack",
]
contrasts = [
    ("slack", "base"),
    ("coverage", "base"),
    ("slack", "coverage"),
    ("floor", "base"),
    ("both", "floor"),
    ("both", "base"),
    ("full", "base"),
    ("wide", "base"),
]


def evaluate(d, scope, nboot=1000):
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
    summary = []
    pairs = []
    roll = {}
    qs = {}
    for p in names:
        model, v = p.split("_")
        q = predict_queue(d, p)
        qs[p] = q
        row = stats(d, p, q)
        roll[p] = draws(d, p, ids, w)
        assert abs(row["gini"] - roll[p][0][0]) < 1e-10 and row["hits"] == roll[p][1][0]
        covered = d.slack.notna().values
        row.update(
            covered_hits=int(d.y[q & covered].sum()),
            other_hits=int(d.y[q & ~covered].sum()),
            covered_alerts=int((q & covered).sum()),
        )
        summary.append(dict(scope=scope, model=model, variant=v, **row))
        for m, u in d.groupby("month"):
            month.append(
                dict(
                    scope=scope,
                    model=model,
                    variant=v,
                    month=m,
                    **stats(u, p, q[u.index]),
                )
            )
    mo = pd.DataFrame(month)
    for model in ["A", "B", "C", "A10"]:
        for v, r in contrasts[:1] if model == "A10" else contrasts:
            p = model + "_" + v
            ref = model + "_" + r
            a, b = roll[p], roll[ref]
            filt = mo[mo.model == model]
            change = (
                filt[filt.variant == v].hits.values
                - filt[filt.variant == r].hits.values
            )
            inc = qs[p] & ~qs[ref]
            out = qs[ref] & ~qs[p]
            row = dict(
                scope=scope,
                model=model,
                variant=v,
                ref=r,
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
    for p in names:
        d["alert_" + p] = qs[p].astype(int)
    d.to_csv(OUT / ("queues_" + scope + ".csv"), index=False, float_format="%.17g")
    return pd.DataFrame(summary), mo, pd.DataFrame(pairs)


def main():
    d = read(OUT / "scores.csv")
    frames = [
        evaluate(d.copy(), "all"),
        evaluate(d[d.slack.notna()].reset_index(drop=True), "covered"),
    ]
    results = {}
    for key, vals in zip(["summary", "monthly", "paired"], zip(*frames)):
        results[key] = pd.concat(vals, ignore_index=True)
        results[key].to_csv(OUT / (key + ".csv"), index=False)
    summary = results["summary"]
    print(
        summary[summary.variant.isin(["base", "slack"])].round(5).to_string(index=False)
    )
    pairs = results["paired"]
    print(
        pairs[(pairs.variant == "slack") & (pairs.ref == "base")]
        .round(5)
        .to_string(index=False)
    )
    full = results["monthly"]
    kk = ["scope", "model", "month", "n", "funds", "known", "events", "alerts"]
    rows = (
        full[full.variant == "base"]
        .drop(columns=["variant"])
        .merge(
            full[full.variant == "slack"].drop(columns=["variant"]),
            on=kk,
            suffixes=("_base", "_slack"),
            validate="1:1",
        )
    )
    rows["delta"] = rows.hits_slack - rows.hits_base
    rows["scope"] = rows.scope.map({"all": "Todos", "covered": "Com folga disponível"})
    rows["model"] = rows.model.map(
        {
            "A": "A · Tabular",
            "B": "B · Grafo",
            "C": "C · Relacional",
            "A10": "A10 · Controle compacto",
        }
    )
    rows = rows.drop(columns="funds").rename(
        columns={
            "scope": "Fila",
            "model": "Modelo",
            "month": "Competência",
            "n": "Fundos",
            "known": "Com rótulo",
            "events": "Eventos",
            "alerts": "Vagas",
            "hits_base": "Acertos sem",
            "hits_slack": "Acertos com",
            "delta": "Diferença",
            "unknown_selected_base": "Sem rótulo na fila antes",
            "unknown_selected_slack": "Sem rótulo na fila depois",
            "recall_base": "Captura sem",
            "recall_slack": "Captura com",
            "precision_known_base": "Precisão conhecida sem",
            "precision_known_slack": "Precisão conhecida com",
            "gini_base": "Gini mensal sem",
            "gini_slack": "Gini mensal com",
        }
    )
    rows.to_csv(
        "FIDC_Folga_Incremental_Mensal.csv",
        index=False,
        sep=";",
        decimal=",",
        encoding="utf-8-sig",
        float_format="%.7f",
    )


if __name__ == "__main__":
    with threadpool_limits(limits=1, user_api="blas"):
        main()
