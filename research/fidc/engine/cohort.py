"""Deterministic March 2021 cohort, all eligible filings with no hash subsample."""

import pandas as pd, numpy as np, sys, hashlib
from pathlib import Path
from reader import parse
from defusedxml import ElementTree as ET

d = pd.read_csv(
    "metadata/march.csv", names=["fund", "xml", "time", "ver"], dtype={"fund": str}
)
d = d.sort_values(["time", "ver", "xml"]).drop_duplicates("fund", keep="last")
assert d.time.lt(202105010000).all()
rows = []
for r in d.itertuples():
    f = Path("xml") / str(r.xml)
    row = dict(fund=r.fund, xml=r.xml, time=r.time)
    if not f.is_file():
        row["status"] = "missing"
    else:
        try:
            raw = f.read_bytes()
            row["sha256"] = hashlib.sha256(raw).hexdigest()
            x, _ = parse(raw, r.fund, "2021-03")
            row["status"] = "ok" if x["pl"] >= 10000000 and x["valid"] else "outside"
        except (ValueError, ET.ParseError, TypeError) as err:
            row["status"] = str(err)
    rows.append(row)
x = pd.DataFrame(rows)
print(x.status.value_counts())
x.to_csv("metadata/cohort.csv", index=False)
x[x.status == "missing"].xml.to_csv("retry_march.txt", index=False, header=False)
if not x.status.eq("missing").any():
    Path("candidates.txt").write_text(
        "".join(f + "\n" for f in sorted(x.loc[x.status == "ok", "fund"]))
    )
