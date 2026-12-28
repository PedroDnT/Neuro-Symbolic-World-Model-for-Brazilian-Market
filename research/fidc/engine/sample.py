"""Sample first unseen fund by deterministic hash per filing month. No outcomes."""

from pathlib import Path
import csv, hashlib
from collections import defaultdict

R = Path("extra").resolve()


def sample(until="2026-02"):
    old = set((R.parent / "old_ids.txt").read_text().split())
    gr = defaultdict(list)
    for r in csv.DictReader((R.parent / "docs/events.csv").open()):
        if r["kind"] != "regulation" or r["fund"] in old or r["filed"][:7] > until:
            continue
        gr[r["filed"][:7]].append(r)
    used = set()
    chosen = []
    for month, rows in sorted(gr.items()):
        latest = {}
        for row in sorted(
            rows, key=lambda x: (x["filed"], int(x["version"] or 0), int(x["id"]))
        ):
            if row["fund"] not in used:
                latest[row["fund"]] = row
        if not latest:
            continue
        r = min(
            latest.values(),
            key=lambda k: hashlib.sha256(
                ("FIDC-EXTRA-REG-01|" + k["id"]).encode()
            ).digest(),
        )
        used.add(r["fund"])
        chosen.append(
            {k: r[k] for k in ["fund", "id", "filed", "reference", "version"]}
        )
    return chosen


if __name__ == "__main__":
    pick = sample()
    for t in ("2021-12", "2022-09", "2023-05", "2024-06", "2025-08", "2026-01"):
        assert sample(t) == [x for x in pick if x["filed"][:7] <= t]
    with (R / "selection.csv").open("w") as f:
        writer = csv.DictWriter(f, fieldnames=pick[0])
        writer.writeheader()
        writer.writerows(pick)
    print(
        len(pick), "regulations, all in distinct filing months. Six truncations passed."
    )
