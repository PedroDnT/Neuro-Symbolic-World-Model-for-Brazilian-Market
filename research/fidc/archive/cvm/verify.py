"""Replay the neural models with outcome columns removed."""
import numpy as np
import pandas as pd

MODELS = ("A", "B", "C")
WINDOW = set(pd.period_range("2024-01", "2026-03", freq="M").astype(str))


def check(condition, detail):
    if not condition:
        raise ValueError(detail)


def verify_inference(test, branches, scores, forward, *, extra_features=()):
    """Use only past/current inputs to replay the fitted residual network.

    Pass the four arguments as test, branches, scores, models.forward. The
    function verifies test-path integrity and recomputes every score after
    deleting outcomes. For augmented models supply the explicit list of
    as-of extra_features. It cannot establish vintage or training integrity.
    """
    from scipy.special import expit

    df, paths = test
    check(not df.duplicated(["fund", "month"]).any(), "Duplicate test key")
    check(df.month.isin(WINDOW).all(), "Out-of-period test rows")
    check(not paths.fund.eq(paths.peer).any(), "Self path")
    check(not paths.duplicated(["i", "cedente", "peer"]).any(), "Duplicate peer path")
    check(paths.i.isin(range(len(df))).all(), "Path destination out of bounds")
    owners = df.iloc[paths.i.to_numpy(dtype=int)]
    for key in ("fund", "month", "row"):
        check(np.array_equal(owners[key].to_numpy(), paths[key].to_numpy()),
              f"Path destination mismatch in {key}")
    count = paths.groupby("i")["peer"].nunique().reindex(range(len(df)), fill_value=0)
    check(np.array_equal(count.to_numpy(), df.nb_n.to_numpy()), "Incorrect neighbor count")
    # Strip all label and future fields. Neither a fund ID nor eligibility is
    # required for predictions once paths and rows have been selected.
    restricted = {"y", "rise", "max_rise", "known", "eligible", "fund", "month", "t", "row"}
    check(not restricted.intersection(extra_features), "Forbidden replay input")
    visible = df[["d", "dchg3", "dchg6", "log_recv", "over90_share", "due30_share",
                  "retention_share", "top_cedente_share", "n_cedentes", "months_reported",
                  "nb_n", "nb_dchg3_mean", "nb_dchg3_max", "nb_d_mean", *extra_features]].copy()
    messages = paths[["i", "peer_d", "peer_dchg3", "share", "peer_share"]].copy()
    clean = visible, messages
    base = forward(clean, branches["A"])
    isolated = visible.nb_n.eq(0).to_numpy()
    for k in MODELS:
        check(branches[k]["mode"] == k, f"Unexpected branch {k}")
        correction = np.zeros(len(df)) if k == "A" else forward(clean, branches[k])
        check((correction[isolated] == 0).all(), f"{k} changes isolated rows")
        np.testing.assert_allclose(expit(base + correction), scores[k], rtol=0, atol=1e-12,
                                   err_msg=f"{k} differs without outcome columns")
    return {"test_rows": len(df), "paths": len(paths), "isolated": int(isolated.sum()),
            "replay_without_targets": True}
