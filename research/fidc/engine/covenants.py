"""Independent historical gate for own-fund subordination covenants, evaluated before outcomes."""

from design import *
import hashlib
from pathlib import Path
from sample import sample

OUT = Path("test_slack")
OUT.mkdir(exist_ok=True)


def load_rules(new=True):
    f = read(
        "inputs/rules.csv", parse_dates=["time", "reference", "effective_override"]
    )
    f["origin"] = "anterior"
    assert len(f) == 497 and f.fund.nunique() == 75 and f.id.is_unique
    if new:
        n = read(
            "extra/evidence.csv",
            parse_dates=["filed", "reference", "effective_override"],
        )
        expected = pd.DataFrame(sample())
        assert list(n.id.astype(str)) == list(expected.id) and list(n.fund) == list(
            expected.fund
        )
        assert not set(n.fund) & set(Path("old_ids.txt").read_text().split())
        n = n[n.kind.ne("reject")].rename(columns={"filed": "time"}).copy()
        n["origin"] = "nova"
        n["floor"] = normalize(n)
        f = pd.concat([f, n], ignore_index=True)
    assert (
        f.id.is_unique
        and f.threshold.notna().all()
        and np.allclose(f.floor, normalize(f))
    )
    assert f.kind.isin(["sub_min", "pl_senior_min", "senior_max"]).all()
    assert f.floor.gt(0).all() and f.floor.lt(1).all()
    assert f.sha256_pdf.str.fullmatch("[0-9a-f]{64}").all()
    assert f.page.ge(1).all()
    assert f.apply(lambda r: r.url.endswith("id=" + str(r.id)), axis=1).all()
    e = read("docs/events.csv", parse_dates=["filed", "reference"])
    m = f.merge(
        e.loc[e.kind.eq("regulation"), ["fund", "id", "filed", "reference", "version"]],
        on=["fund", "id", "reference", "version"],
        validate="1:1",
    )
    assert len(m) == len(f) and m.filed.eq(m.time).all()
    f["strict"] = f.cnpj_in_text.eq(True) & f.threshold_on_page.eq(True)
    f["page"] = f.page.astype(int)
    f["version"] = f.version.astype(int)
    return f, e


def normalize(f):
    return np.select(
        [f.kind.eq("sub_min"), f.kind.eq("senior_max"), f.kind.eq("pl_senior_min")],
        [f.threshold, 1 - f.threshold, 1 - 1 / f.threshold],
        default=np.nan,
    )


def adjustments(x, e):
    # Additional information disclosed in m+1 referring to m or earlier overrides any stale version.
    c = e[
        e.kind.isin(["regulation", "amendment", "annex", "reorg", "change_admin"])
    ].copy()
    c["month"] = (c.filed.dt.to_period("M") - 1).astype(str)
    retro = c.reference.isna() | c.reference.lt(c.filed.dt.to_period("M").dt.start_time)
    c = c[retro].copy()
    assert c.filed.le((pd.PeriodIndex(c.month, freq="M") + 1).end_time).all()
    return pd.MultiIndex.from_frame(x[KEY]).isin(pd.MultiIndex.from_frame(c[KEY]))


def panel(new=True, cut=None):
    x, ced, prev = assemble(cut=cut)
    f, e = load_rules(new)
    if cut:
        e = e[e.filed.le(x.decision.max())]
    # Apply the earlier latest-version, freshness and unmatched amendment gates to all filings,
    # not just versions with known features. No fallback to a superseded document.
    z = timeline(x, e, f, read("cadastro/prestadores.csv"))
    z = z.merge(f[["id", "origin", "strict", "clause", "url"]], on="id", validate="m:1")
    retro = adjustments(x, e)
    x.loc[retro, ["manager", "custodian", "auditor"]] = np.nan
    z["retro"] = z.xml.isin(x.loc[retro, "xml"])
    z = z.merge(
        x[["xml", "pl", "decision", "scoreable", "filed"]].rename(
            columns={"filed": "report_filed"}
        ),
        on="xml",
        validate="1:1",
    )
    z["tranches_ok"] = (
        z.valid & (z.pl * z.senior_pl).ge(0.01) & (z.pl * z.sub_pl).ge(0.01)
    )
    z["eligible_wide"] = z.tranches_ok & ~z.retro
    z["eligible"] = z.eligible_wide & z.strict
    z["slack_pp"] = 100 * z.slack.where(z.eligible)
    z["floor_pp"] = 100 * z.floor.where(z.eligible)
    z["observed_pp"] = 100 * z.observed.where(z.eligible)
    assert z.filed.lt(z.start).all() and z.reference.lt(z.start).all()
    assert z.report_filed.le(z.decision).all() and not z.duplicated(KEY).any()
    # Rebuild all five fields from dated evidence, discarding previous derived features.
    x = x.drop(columns=CONTRACT + ["id"])
    active = z.set_index("xml")
    x["rule_id"] = x.xml.map(active.id.where(active.eligible))
    for field in ["slack", "floor"]:
        x[field] = x.xml.map(active[field].where(active.eligible))
        x["wide_" + field] = x.xml.map(active[field].where(active.eligible_wide))
    x["slack_change_3m"] = x.slack - lag(x, "slack")
    x["floor_change_3m"] = x.floor - lag(x, "floor")
    x["proximity"] = np.maximum(0.05 - x.slack, 0.0)
    assert x.slack.notna().equals(x.floor.notna()) and not x.duplicated(KEY).any()
    assert not set(LOCAL + PEER) & {
        "rule_id",
        "wide_floor",
        "wide_slack",
        "origin",
        "strict",
    }
    return x, ced, z, f


def mask(x, v):
    # Keep the same tensors for C. No change to the graph or sample by variant.
    d = x.copy()
    d[CONTRACT] = np.nan
    if v == "coverage":
        d["slack"] = np.where(x.slack.notna(), 1.0, np.nan)
    elif v == "wide":
        d["slack"] = x.wide_slack
    elif v == "base":
        pass
    else:
        cols = {
            "floor": ["floor"],
            "slack": ["slack"],
            "both": ["floor", "slack"],
            "full": CONTRACT,
        }[v]
        d[cols] = x[cols]
    return d


if __name__ == "__main__":
    x, ced, z, f = panel()
    print(f.groupby(["origin", "strict", "kind"]).size())
    print(z.groupby(["origin", "eligible", "retro"]).size())
    f[
        [
            "fund",
            "id",
            "time",
            "reference",
            "version",
            "effective_override",
            "kind",
            "threshold",
            "floor",
            "page",
            "clause",
            "notes",
            "origin",
            "strict",
            "cnpj_in_text",
            "threshold_on_page",
            "url",
            "sha256_pdf",
        ]
    ].to_csv(OUT / "floors.csv", index=False)
    z.to_csv(OUT / "applicability.csv", index=False)
    q = z[
        z.eligible & z.scoreable & (z.month.between(*TRAIN) | z.month.between(*TEST))
    ].copy()
    q["period"] = np.where(q.month.between(*TRAIN), "treino", "teste")
    q[
        [
            "period",
            "fund",
            "month",
            "decision",
            "xml",
            "report_filed",
            "id",
            "filed",
            "reference",
            "effective_override",
            "kind",
            "threshold",
            "floor_pp",
            "observed_pp",
            "slack_pp",
            "page",
            "clause",
            "url",
            "origin",
        ]
    ].sort_values(["month", "fund"]).to_csv(OUT / "observed.csv", index=False)
