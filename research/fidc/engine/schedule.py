import pandas as pd
import numpy as np
from pathlib import Path


def choose():
    d = pd.concat(
        [
            pd.read_csv(
                p,
                names=[
                    "fund",
                    "xml",
                    "received",
                    "reference",
                    "version",
                    "nowstatus",
                    "situation",
                ],
                dtype={"fund": str, "reference": str},
            )
            for p in sorted(Path("metadata").glob("20*.csv"))
        ],
        ignore_index=True,
    )
    assert not d.duplicated(["fund", "xml"]).any()
    d["filed"] = pd.to_datetime(d.received, format="%Y%m%d%H%M")
    m = pd.to_datetime(d.reference, format="%Y%m%d").dt.to_period("M")
    d["month"] = m.astype(str)
    d["asof"] = (m + 1).dt.to_timestamp(how="end")
    d["version"] = pd.to_numeric(d.version, errors="coerce")
    w = (
        d[d.filed.ge(m.dt.to_timestamp()) & d.filed.le(d["asof"])]
        .sort_values(["filed", "version", "xml"], na_position="first")
        .copy()
    )
    w["prior_versions"] = w.groupby(["fund", "month"]).cumcount()
    w = w.drop_duplicates(["fund", "month"], keep="last").copy()
    w["superseded_later"] = pd.MultiIndex.from_frame(w[["fund", "month"]]).isin(
        pd.MultiIndex.from_frame(d.loc[d.filed > d["asof"], ["fund", "month"]])
    )
    return w.sort_values(["fund", "month"])


if __name__ == "__main__":
    w = choose()
    assert w.fund.nunique() == 239 and w.month.nunique() == 70
    assert set(w.loc[w.month.eq("2021-03"), "xml"]) == set(
        pd.read_csv("metadata/cohort.csv").query('status=="ok"').xml
    )
    w.to_csv("metadata/selected.csv", index=False)
    w.xml.to_csv("all.txt", index=False, header=False)
    print(len(w), w.fund.nunique(), w.month.nunique(), w.superseded_later.sum())
