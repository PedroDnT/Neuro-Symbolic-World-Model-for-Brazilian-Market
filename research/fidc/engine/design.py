"""Construct the available graph at each decision, before joining any future outcome."""

import pandas as pd
import numpy as np
from pathlib import Path
from reader import valid_cnpj
from scipy.sparse import csr_matrix, diags

KEY = ["fund", "month"]
TRAIN = ("2021-04", "2023-05")
TEST = ("2024-01", "2026-03")
BASE = "d dchg3 dchg6 log_recv over90_share due30_share retention_share top_cedente_share n_cedentes months_reported".split()
EXTRA = "repurchase_nav substitution_nav liquidity_0_nav liquidity_30_nav liquidity_90_nav liquidity_gt360_nav buy_mean_bounded buy_nonzero sell_mean_bounded sell_nonzero early_retained_nav early_unretained_nav subordination_share subscriptions_nav redemptions_nav sector_hhi".split()
SHARES = "exclusive closed senior_n sub_n senior_max sub_max guarantee_ratio administrator_change prior_versions restates_3m".split()
CONTRACT = "floor slack slack_change_3m floor_change_3m proximity".split()
DOCS = "doc_material_3m doc_rating_6m doc_meeting_3m doc_rule_3m doc_offer_3m doc_amendment_6m doc_change_admin_6m doc_meeting_minutes_3m doc_revision_3m doc_total_3m".split()
RATINGS = ["rated_senior", "rated_subordinate", "senior_below_A"]
LOCAL = BASE + EXTRA + SHARES + CONTRACT + DOCS + RATINGS
PEER = "d dchg3 dchg6 over90_share log_recv retention_share subordination_share liquidity_30_nav guarantee_ratio restates_3m doc_material_3m doc_rating_6m doc_rule_3m doc_meeting_3m floor slack slack_change_3m senior_below_A".split()
RELS = ["cedente", "administrator", "manager", "custodian", "auditor", "agency"]


def read(p, **kw):
    return pd.read_csv(
        p,
        dtype={"fund": str, "administrator": str, "cnpj": str, "cedente": str},
        float_precision="round_trip",
        **kw,
    )


def timeline(x, events, rules, roles):
    periods = pd.PeriodIndex(x.month, freq="M")
    left = (
        x[KEY + ["xml", "valid", "senior_pl", "sub_pl"]]
        .assign(start=periods.start_time, end=periods.end_time)
        .sort_values("end")
    )
    r = events[events.kind == "regulation"][
        ["fund", "id", "filed", "reference", "version"]
    ].copy()
    early = rules.loc[
        rules.time.lt("2020-12-01") & (~rules.id.isin(r.id)),
        ["fund", "id", "time", "reference", "version"],
    ].rename(columns={"time": "filed"})
    r = pd.concat([r, early], ignore_index=True)
    r["reference"] = pd.to_datetime(r.reference)
    r = r.sort_values(["filed", "version", "id"])
    z = pd.merge_asof(
        left, r, left_on="end", right_on="filed", by="fund", direction="backward"
    )
    ch = events.loc[
        events.kind.isin(["amendment", "annex", "change_admin", "reorg"]),
        ["fund", "filed", "reference"],
    ].rename(columns={"filed": "amended", "reference": "am_ref"})
    z = pd.merge_asof(
        z,
        ch.sort_values("amended"),
        left_on="end",
        right_on="amended",
        by="fund",
        direction="backward",
    )
    # No revival of a superseded rule. Suspend after unmatched amendments.
    ok = (
        z.amended.isna()
        | z.amended.lt(z.filed)
        | ((z.amended == z.filed) & z.am_ref.le(z.reference))
    )
    z = z[
        ok
        & z.filed.lt(z.start)
        & z.reference.lt(z.start)
        & z.reference.ge(z.filed.dt.normalize() - pd.Timedelta(days=90))
    ].copy()
    z = z.merge(
        rules[
            [
                "fund",
                "id",
                "kind",
                "effective_override",
                "floor",
                "threshold",
                "page",
                "sha256_pdf",
            ]
        ],
        on=["fund", "id"],
        how="inner",
        validate="m:1",
    )
    z = z[z.effective_override.isna() | z.effective_override.lt(z.start)].copy()
    z["id"] = z.id.astype(int)
    assert z.filed.lt(z.start).all() and not z.duplicated(KEY).any()
    # Every service provider belongs to this version, including the evidence hash.
    g = roles.merge(
        rules[["id", "fund", "sha256_pdf"]],
        on=["id", "fund", "sha256_pdf"],
        validate="m:1",
    )
    assert len(g) == len(roles) and g.cnpj.map(valid_cnpj).all()
    rwide = g.pivot(index=["fund", "id"], columns="role", values="cnpj").reset_index()
    z = z.merge(rwide, on=["fund", "id"], how="left", validate="m:1")
    for c in ["manager", "custodian", "auditor"]:
        if c not in z:
            z[c] = np.nan
    z["observed"] = np.where(z.kind.eq("sub_min"), z.sub_pl, 1 - z.senior_pl)
    z["slack"] = (z.observed - z.floor).where(z.valid)
    z["floor"] = z.floor.where(z.valid)
    return z.sort_values(KEY)


def lag(x, col, k=3):
    ix = pd.MultiIndex.from_arrays([x.fund, x.t - k])
    return x.set_index(["fund", "t"])[col].reindex(ix).to_numpy()


def assemble(folder="inputs", cut=None):
    x = (
        read(Path(folder) / "panel.csv", parse_dates=["filed"])
        .sort_values(["month", "fund"])
        .reset_index(drop=True)
    )
    if cut:
        x = x[x.month.le(cut)].copy()
    assert not x.duplicated(KEY).any() and x.xml.is_unique
    x["t"] = pd.PeriodIndex(x.month, freq="M").asi8
    x["decision"] = (pd.PeriodIndex(x.month, freq="M") + 1).end_time
    assert x.filed.le(x.decision).all()
    start = pd.read_csv("metadata/cohort.csv", dtype={"fund": str}).query(
        'status=="ok"'
    )
    assert set(x.fund) <= set(start.fund)
    # History is frozen at each reference month's original decision cutoff.
    total = lambda k: x["V_" + k].fillna(0) + x["VI_" + k].fillna(0)
    od, due = total("od"), total("due")
    recv = (od + due).where(x[["V_due", "V_od", "VI_due", "VI_od"]].notna().any(axis=1))
    x["recv"] = recv
    x["d"] = od / recv.where(recv > 0)
    x["over90_share"] = total("od90") / od.where(od > 0)
    x["due30_share"] = total("due30") / due.where(due > 0)
    x["retention_share"] = (x.V_od.fillna(0) + x.V_due.fillna(0)) / recv.where(recv > 0)
    x["log_recv"] = np.log1p(recv.where(recv > 0))
    x["months_reported"] = x.d.notna().groupby(x.fund).cumsum()
    x["dchg3"] = x.d - lag(x, "d", 3)
    x["dchg6"] = x.d - lag(x, "d", 6)
    before = lag(x, "administrator", 1)
    x["administrator_change"] = np.where(
        pd.notna(before) & x.administrator.notna(),
        (before != x.administrator).astype(float),
        np.nan,
    )
    ced = read(Path(folder) / "cedentes.csv")
    x = x.join(
        ced.groupby("xml").share.agg(top_cedente_share="max", n_cedentes="size"),
        on="xml",
    )
    x["n_cedentes"] = x.n_cedentes.fillna(0)
    events = read("docs/events.csv", parse_dates=["filed", "reference"])
    regs = read(
        "inputs/rules.csv", parse_dates=["time", "reference", "effective_override"]
    )
    roles = read("cadastro/prestadores.csv")
    if cut:
        events = events[events.filed.le(x.decision.max())]
    z = timeline(x, events, regs, roles)
    x = x.merge(
        z[["xml", "manager", "custodian", "auditor", "id", "floor", "slack"]],
        on="xml",
        how="left",
        validate="1:1",
    )
    x["slack_change_3m"] = x.slack - lag(x, "slack")
    x["floor_change_3m"] = x.floor - lag(x, "floor")
    x["proximity"] = np.maximum(0.05 - x.slack, 0.0)
    for src in ["docs/features.csv", "docs/restates_features.csv"]:
        x = x.merge(read(src), on=KEY, how="left", validate="1:1")
    if Path("ratings/monthly.csv").is_file():
        gr = read("ratings/monthly.csv")
        cutoffs = (pd.PeriodIndex(gr.month, freq="M") + 1).end_time
        assert (
            pd.to_datetime(gr.filed).le(cutoffs).all()
            and pd.to_datetime(gr.reference).le(cutoffs).all()
        )
        x = x.merge(gr[KEY + RATINGS + ["agency"]], on=KEY, how="left", validate="1:1")
    else:
        assert folder != "inputs"
        for k in RATINGS + ["agency"]:
            x[k] = np.nan
    # Scoring eligibility uses only the present and the past, including in peer selection.
    x["scoreable"] = x.d.notna() & x.dchg3.notna() & x.recv.ge(1e7)
    assert not set(LOCAL + PEER) & {
        "y",
        "rise",
        "known",
        "fund",
        "filed",
        "decision",
        "month",
        "id",
        "xml",
        "nowstatus",
    }
    assert len(LOCAL) == len(set(LOCAL)) and set(PEER) <= set(LOCAL)
    assert not np.isinf(x[LOCAL].astype(float).values).any()
    return x, ced, z


def label(x):
    out = x.copy()
    vals = np.column_stack([lag(x, "d", -k) for k in range(2, 8)])
    out["known"] = np.isfinite(vals).sum(axis=1)
    rise = np.where(np.isfinite(vals), vals, -np.inf).max(axis=1) - x.d
    out["y"] = (rise >= 0.05).astype(float).where(out.known.ge(3) & x.scoreable)
    return out


def nodes(x, ced):
    # Numeric indices are local to the immutable panel. No ID is a model covariate.
    edge = (
        x[["month", "xml", "fund"]]
        .assign(i=x.index)
        .merge(ced, on="xml", validate="1:m")
    )
    out = [
        edge.assign(
            role="cedente", entity=edge.cedente, weight=np.sqrt(edge.share / 100.0)
        )
    ]
    for role in RELS[1:]:
        ids = x[role].dropna()
        if role != "agency":
            assert ids.map(valid_cnpj).all()
        out.append(
            x.loc[ids.index, ["month", "xml", "fund"]].assign(
                i=ids.index, role=role, entity=ids, weight=1.0
            )
        )
    return pd.concat(out, ignore_index=True)[
        ["month", "fund", "xml", "i", "role", "entity", "weight"]
    ]


def make_graph(x, links, exclude=None, types=None):
    graphs = {}
    coverage = []
    N = len(x)
    is_train = x.month.between(*TRAIN)
    is_test = x.month.between(*TEST)
    keep = is_train | is_test
    for typ in types or RELS:
        z = links[links.role.eq(typ) & links.i.isin(x.index[keep])].copy()
        code = (
            pd.factorize(pd.MultiIndex.from_frame(z[["month", "entity"]]))[0]
            if len(z)
            else np.array([], int)
        )
        h = csr_matrix(
            (z.weight.values, (z.i.to_numpy(), code)),
            shape=(N, int(code.max() + 1) if len(z) else 0),
        )
        # Products of weights give the geometric mean of exposure shares on cedente paths.
        if exclude and typ == exclude[0]:
            z = z[z.entity.ne(exclude[1])]
            code = (
                pd.factorize(pd.MultiIndex.from_frame(z[["month", "entity"]]))[0]
                if len(z)
                else np.array([], int)
            )
            h = csr_matrix(
                (z.weight.values, (z.i.to_numpy(), code)),
                shape=(N, int(code.max() + 1) if len(z) else 0),
            )
        a = (h @ h.T).tocsr()
        a.setdiag(0)
        a.eliminate_zeros()
        i, j = a.nonzero()
        assert (i != j).all() and np.array_equal(x.month.values[i], x.month.values[j])
        size = np.diff(a.indptr)
        totals = a.sum(axis=1).A1
        adj = diags(1 / np.where(totals > 0, totals, 1)) @ a
        graphs[typ] = (adj.tocsr(), size, totals)
        for name, sel in [
            ("train", is_train & x.scoreable & x.y.notna()),
            ("test", is_test & x.scoreable),
        ]:
            k = z.loc[z.i.isin(x.index[sel])]
            coverage.append(
                dict(
                    stage=name,
                    role=typ,
                    n=int(sel.sum()),
                    with_role=k.i.nunique(),
                    entities=k.entity.nunique(),
                    connected=int((size[sel] > 0).sum()),
                    funds=x.loc[sel & (size > 0), "fund"].nunique(),
                    directed_pairs=int(size[sel].sum()),
                )
            )
    return graphs, pd.DataFrame(coverage)


def most_connected(x, links, typ):
    # Only months of training decide which entity to remove.
    z = links[links.role.eq(typ) & links.month.between(*TRAIN)]
    g = z.groupby(["month", "entity"]).size().rename("n").reset_index()
    r = (
        g.assign(paths=g.n * (g.n - 1))
        .groupby("entity")
        .paths.sum()
        .sort_values(ascending=False)
    )
    return r.index[0], int(r.iloc[0]), int(r.sum())
