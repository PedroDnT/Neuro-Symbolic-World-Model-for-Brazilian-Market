"""Build the standalone aggregate FIDC report. Python standard library only."""

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
MODELS = ("A", "B", "C", "A10")
STATS = "n funds known events alerts unknown_selected hits gini"
PAIR = "changed wins ties losses gini gini_lo gini_hi hits hits_lo hits_hi"
MONTHS = [f"{2024 + i // 12}-{1 + i % 12:02}" for i in range(27)]


def rows(path):
    with (HERE / "results" / (path + ".csv")).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def numeric(row, fields):
    """Whitelist numeric columns so no row keys, text or document IDs reach the output."""
    values = {}
    for key in fields.split():
        raw = row[key]
        values[key] = None if not raw else int(raw) if raw.isdigit() else round(float(raw), 7)
    return values


def index_by(rows_in, *keys):
    result = {}
    for row in rows_in:
        key = tuple(row[k] for k in keys)
        if key in result:
            raise ValueError(f"Duplicate aggregate: {key}")
        result[key] = row
    return result


def series(stats, months, *key):
    total = numeric(stats[key], STATS)
    monthly = [numeric(months[key + (m,)], "n known events alerts hits") for m in MONTHS]
    for field in ("n", "known", "events", "alerts", "hits"):
        if sum(item[field] for item in monthly) != total[field]:
            raise ValueError(f"Monthly and pooled {field} disagree for {key}")
    if any((m["n"] + 9) // 10 != m["alerts"] for m in monthly):
        raise ValueError(f"Monthly review budget mismatch for {key}")
    total["months"] = monthly
    return total


def data():
    stats = index_by(rows("slack/summary"), "scope", "model", "variant")
    months = index_by(rows("slack/monthly"), "scope", "model", "variant", "month")
    pairs = index_by(rows("slack/paired"), "scope", "model", "variant", "ref")
    controls = index_by(rows("slack/compact_posthoc"), "scope", "ref")
    coverage = index_by(rows("slack/coverage"), "stage", "kind")
    report = {"dates": MONTHS}
    for scope in ("all", "covered"):
        block = {}
        for model in MODELS:
            key = (scope, model)
            base = series(stats, months, *key, "base")
            slack = series(stats, months, *key, "slack")
            diff = numeric(pairs[key + ("slack", "base")], PAIR)
            if slack["hits"] - base["hits"] != diff["hits"]:
                raise ValueError(f"Inconsistent paired difference for {key}")
            if any(x[f] != y[f] for x, y in zip(base["months"], slack["months"])
                   for f in ("n", "known", "events", "alerts")):
                raise ValueError(f"Different cohorts for {key}")
            block[model] = {"base": base, "slack": slack, "diff": diff}
        block["controls"] = [numeric(controls[scope, k], "gini hits") for k in
                             ("base", "flag", "floor", "observable", "slack")]
        block["margin"] = numeric(controls[scope, "observable"], "hits_lo hits_hi")
        report[scope] = block
    report["coverage"] = numeric(coverage["test", "strict"], "n funds protocols")
    stats = index_by(rows("network/summary"), "model")
    months = index_by(rows("network/monthly"), "model", "month")
    pairs = index_by(rows("network/paired"), "model", "ref")
    net = {model: series(stats, months, model) for model in MODELS}
    for model in ("B", "C"):
        net[model]["diff"] = numeric(pairs[model, "A"], PAIR)
    net["connected"] = int(index_by(rows("network/counts"), "stage")["test",]["connected"])
    roles = index_by(rows("network/coverage"), "stage", "role")
    net["roles"] = [int(roles["test", role]["connected"]) for role in
                    ("administrator", "manager", "custodian", "cedente", "agency", "auditor")]
    catalog = rows("network/ontology_coverage")
    counts = Counter(r["estado"] for r in catalog if r["tipo"] == "Neuro")
    net["schema"] = [sum(counts.values()), counts["local"], counts["rede"],
                     sum(r["tipo"] == "Extensão" and r["estado"] == "rede" for r in catalog)]
    report["network"] = net
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail if the checked-in page is stale")
    args = parser.parse_args()
    payload = json.dumps(data(), separators=(",", ":"), allow_nan=False)
    template = (HERE / "ui" / "template.html").read_text(encoding="utf-8")
    if template.count("/*AGGREGATES*/") != 1:
        raise ValueError("Expected one aggregate placeholder")
    result = template.replace("/*AGGREGATES*/", payload).encode("utf-8")
    output = HERE / "index.html"
    if args.check:
        if output.read_bytes() != result:
            raise SystemExit("Rebuild index.html with python build_dashboard.py")
    else:
        output.write_bytes(result)
    print(f"{output.name}: {len(result):,} bytes")


if __name__ == "__main__":
    main()
