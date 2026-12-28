"""Create FIDC observations and corporate edges from the specific public filing versions."""

import pandas as pd, numpy as np, hashlib, csv, math, sys
from collections import Counter
from pathlib import Path
from defusedxml import ElementTree as et
from reader import valid_cnpj, parse, num, navratio
from schedule import choose


def enrich(raw, row):
    root = et.fromstring(raw)
    for node in root.iter():
        node.tag = node.tag.split("}")[-1]
    head = root.find(".//CAB_INFORM")
    adm = head.findtext("NR_CNPJ_ADM", "").strip()
    # This field is explicitly a CNPJ. Mixed PF/PJ slots never receive zero-padding.
    if len(adm) == 13 and adm.isdigit():
        adm = adm.zfill(14)
    row["administrator"] = adm if valid_cnpj(adm) else None
    row["xml_layout"] = head.findtext("VERSAO", "legacy")
    row["exclusive"] = {"SIM": 1, "NAO": 0, "NÃO": 0}.get(
        head.findtext("FDO_EXCL", "").upper()
    )
    row["closed"] = {"ABERTO": 0, "FECHADO": 1}.get(
        head.findtext("TP_CONDOMINIO", "").upper()
    )
    row["guarantee_ratio"] = navratio(
        num(root, ".//GARANTIA/VLR_GNT_VNC_DRT_CRD"), row["pl"]
    )
    # Keep the new tag distinct. Exclude this variable from fitting under both layouts.
    vals = root.findall(".//RESG_SOLIC/*")
    req = [
        k
        for k in ["VL_PAGO", "VL_TOTAL", "VL_COTAS"]
        if vals and all(n.find(k) is not None for n in vals)
    ]
    row["requests_tag"] = req[0] if len(req) == 1 else None
    amt = [num(n, req[0]) for n in vals] if len(req) == 1 else []
    row["requests_nav"] = (
        navratio(sum(amt), row["pl"]) if amt and all(v >= 0 for v in amt) else None
    )
    series = []
    for n, item in enumerate(root.find(".//DESC_SERIE_CLASSE")):
        qty, price = num(item, "QT_COTAS"), num(item, "VL_COTAS")
        if not (qty > 0 and price >= 0):
            continue
        k = item.tag.rsplit("_", 1)[-1]
        if k not in ("SENIOR", "SUBORD"):
            continue
        series.append(dict(xml=row["xml"], ordinal=n, role=k, amount=qty * price))
    for k, n in [("SENIOR", "senior"), ("SUBORD", "sub")]:
        a = [q["amount"] for q in series if q["role"] == k]
        row[n + "_n"] = len(a)
        row[n + "_max"] = (
            max(a) / row["pl"] if a and row["pl"] > 0 and row["valid"] else np.nan
        )
    return series


def run(partial=False, stream=False):
    d = choose()
    rows = []
    edges = []
    tranches = []
    audit = []
    old = {
        int(r["xml"]): r["sha256"]
        for r in csv.DictReader(open("inputs/previous_hashes.csv"))
    }
    import time

    def ordered():
        pending = list(d.itertuples())
        while pending:
            retry = []
            for v in pending:
                if stream and not Path("xml", str(v.xml)).is_file():
                    retry.append(v)
                else:
                    yield v
            pending = retry
            print("Parsed", len(d) - len(pending), "of", len(d), flush=True)
            if pending:
                time.sleep(8)

    for r in ordered():
        x = dict(
            fund=r.fund,
            month=r.month,
            xml=r.xml,
            filed=r.filed,
            version=r.version,
            prior_versions=r.prior_versions,
        )
        f = Path("xml") / str(r.xml)
        if not f.exists():
            audit.append(dict(**x, status="missing"))
            continue
        raw = f.read_bytes()
        x["sha256"] = hashlib.sha256(raw).hexdigest()
        if r.xml in old and x["sha256"] != old[r.xml]:
            audit.append(dict(**x, status="different_hash"))
            continue
        try:
            attrs, peers = parse(raw, r.fund, r.month)
            row = dict(**x, **attrs)
            series = enrich(raw, row)
        except (ValueError, et.ParseError, TypeError) as err:
            audit.append(dict(**x, status=str(err)))
            continue
        rows.append(row)
        audit.append(dict(**x, status="ok"))
        edges.extend([dict(xml=r.xml, cedente=c, share=v) for c, v in peers.items()])
        tranches.extend(series)
    dest = Path("inputs") if not partial else Path("testdata")
    dest.mkdir(exist_ok=True)
    a = pd.DataFrame(audit)
    a.to_csv(dest / "xml_audit.csv", index=False)
    print(a.status.value_counts(), flush=True)
    if not partial:
        assert not a.status.isin(["missing", "different_hash"]).any()
    panel = pd.DataFrame(rows).sort_values(["fund", "month"])
    a.sort_values(["fund", "month"]).to_csv(dest / "xml_audit.csv", index=False)
    assert not panel.duplicated(["fund", "month"]).any()
    assert panel.filed.le(
        (pd.PeriodIndex(panel.month, freq="M") + 1).to_timestamp(how="end")
    ).all()
    e = pd.DataFrame(edges)
    assert e.cedente.map(valid_cnpj).all()
    e["cedente"] = ["E%06d" % j for j in pd.factorize(e.cedente, sort=True)[0]]
    for name, x in [
        ("panel", panel),
        ("tranches", pd.DataFrame(tranches)),
        ("cedentes", e),
    ]:
        print(name, len(x), flush=True)
        x = x.sort_values(
            {
                "panel": ["fund", "month"],
                "tranches": ["xml", "ordinal"],
                "cedentes": ["xml", "cedente"],
            }[name]
        )
        x.to_csv(dest / (name + ".csv"), index=False, float_format="%.17g")
    print(
        panel.groupby(panel.month.str[:4]).agg(
            {"xml": "count", "administrator": "nunique", "fund": "nunique"}
        )
    )


if __name__ == "__main__":
    run("--partial" in sys.argv, "--stream" in sys.argv)
