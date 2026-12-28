"""Reconcile every effective link with the directed Neuro facts or the two identified extensions."""

from design import *
from ontology import TYPES, schema


def verify():
    x, ced, z = assemble()
    e = nodes(x, ced)
    f = pd.read_csv("results/facts.csv", dtype=str, keep_default_na=False)
    m = schema()
    active = f[f.scope.eq("dated")].copy()
    active["available_at"] = pd.to_datetime(active.available_at, format="mixed")
    assert active.scope.eq("dated").all()
    assert not active.edge.isin(["holds"]).any()

    def subset(triple):
        src, rel, dst = triple
        return active[
            (active.src_type == src) & (active.edge == rel) & (active.dst_type == dst)
        ]

    ids = set(subset(("fund", "issued", "document")).evidence)
    assert set(x.xml.astype(str)) <= ids
    s = subset(("fund", "issued", "share"))
    assert set(s.evidence) <= set(x.xml.astype(str))
    ce = subset(("fund", "has_covenant", "covenant"))
    assert set(zip(ce.src, ce.month, ce.evidence)) == set(
        zip(z.fund, z.month, z.id.astype(str))
    )
    p = subset(("document", "restates", "document"))
    assert (p.src != p.dst).all()
    print(
        "Verified monthly disclosures, share facts, covenant evidence and revision keys."
    )
    checks = []
    for role, triple in TYPES.items():
        b = e[e.role.eq(role)].copy()
        b = b.merge(x[["xml", "decision"]], on="xml", validate="m:1")
        a = subset(triple)
        if role == "agency":
            ratings = subset(("fund", "has_rating", "rating"))
            q = ratings.merge(
                a,
                on=["evidence", "dst", "available_at"],
                suffixes=("_fund", "_agency"),
                validate="1:1",
            )
            q = (
                q[["src_fund", "src_agency", "available_at", "evidence"]]
                .drop_duplicates()
                .rename(columns={"src_fund": "fund", "src_agency": "entity"})
            )
            grades = pd.read_csv("ratings/monthly.csv", dtype=str)[KEY + ["id"]].rename(
                columns={"id": "evidence"}
            )
            tmp = grades.merge(q, on=["fund", "evidence"], validate="m:1")
        else:
            tmp = a.rename(
                columns={"src": "fund", "dst": "entity"}
                if role == "cedente"
                else {"dst": "fund", "src": "entity"}
            )
        test = b.merge(
            tmp[["month", "fund", "entity", "available_at"]],
            on=["month", "fund", "entity"],
            how="left",
            validate="1:1",
        )
        assert test.available_at.le(test.decision).all()
        if role != "agency":
            assert len(test) == len(tmp)
        checks.append(
            dict(role=role, links=len(b), verified=len(test), triple=" / ".join(triple))
        )
    print(pd.DataFrame(checks).to_string(index=False))
    assert sum(r["verified"] for r in checks) == len(e)
    print("PASS. Effective paths traced back to dated facts.", len(e))


if __name__ == "__main__":
    verify()
