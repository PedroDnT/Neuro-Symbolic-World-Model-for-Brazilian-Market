"""Offline checks on the published FIDC studies. No row-level inputs required."""

import csv
from collections import defaultdict
import json
import math
from pathlib import Path
import subprocess
import sys
import unittest
from zipfile import ZipFile

from research.fidc import replay

LAB = Path(__file__).resolve().parents[1] / "research" / "fidc"
MONTHS = [f"{2024 + i // 12}-{i % 12 + 1:02}" for i in range(27)]


def rows(study, name):
    with (LAB / "results" / study / f"{name}.csv").open(encoding="utf-8") as stream:
        return list(csv.DictReader(stream))


def key(row):
    return (row.get("scope", "all"), row["model"], row.get("variant", "network"))


def number(month):
    year, month = map(int, month.split("-"))
    return year * 12 + month


def test_registered_result_and_isolated_vi():
    archive = rows("cvm", "overview")
    assert len(archive) == 54
    for row in archive:
        assert math.isclose(float(row["gini"]), 2 * float(row["auc"]) - 1)
    main = {
        (r["universe"], r["model"]): r
        for r in archive
        if r["family"] == "lgb" and r["variant"] == "base"
    }
    a, b = main["VVI", "A"], main["VVI", "B"]
    assert a["n"] == b["n"] == "51827"
    assert [round(float(r["gini"]), 3) for r in (a, b)] == [0.610, 0.609]
    assert (a["captured"], b["captured"]) == ("3273", "3259")
    assert main["VI", "A"]["n"] == "16043"
    assert main["VI", "A"]["events"] == "5247"


def test_every_queue_and_paired_comparison():
    for study, expected in (("network", 405), ("slack", 1242)):
        groups = defaultdict(list)
        series = rows(study, "monthly")
        assert len(series) == expected
        for row in series:
            groups[key(row)].append(row)
            assert int(row["alerts"]) == (int(row["n"]) + 9) // 10
            assert int(row["hits"]) <= int(row["events"]) <= int(row["known"])
            assert int(row["unknown_selected"]) <= int(row["n"]) - int(row["known"])
            assert int(row["hits"]) + int(row["unknown_selected"]) <= int(row["alerts"])
        totals = {key(r): r for r in rows(study, "summary")}
        assert totals.keys() == groups.keys()
        for k, group in groups.items():
            assert sorted(r["month"] for r in group) == MONTHS
            row = totals[k]
            for col in ("n", "known", "events", "alerts", "hits", "unknown_selected"):
                assert sum(int(r[col]) for r in group) == int(row[col])
            assert math.isclose(
                int(row["hits"]) / int(row["events"]), float(row["recall"])
            )
            cohort = (
                ("4349", "4267", "998", "446")
                if k[0] == "all"
                else ("908", "903", "209", "104")
            )
            assert tuple(row[c] for c in ("n", "known", "events", "alerts")) == cohort
        for row in rows(study, "paired"):
            scope, model, variant = key(row)
            ref = (
                (scope, model, row["ref"])
                if study == "slack"
                else (scope, row["ref"], variant)
            )
            other, baseline = totals[key(row)], totals[ref]
            assert int(other["hits"]) - int(baseline["hits"]) == int(row["hits"])
            assert int(row["new_hits"]) - int(row["lost_hits"]) == int(row["hits"])
            assert math.isclose(
                float(other["gini"]) - float(baseline["gini"]),
                float(row["gini"]),
                abs_tol=1e-10,
            )
            assert sum(int(row[c]) for c in ("wins", "ties", "losses")) == 27


def test_training_has_no_label_overlap():
    for study in ("network", "slack"):
        folds = defaultdict(list)
        for r in rows(study, "folds"):
            folds[r.get("variant", "network")].append(r)
            assert number(r["train_last"]) + 8 == number(r["first_month"])
            assert number(r["label_available"]) < number(r["first_decision"])
            assert r["last_month"] <= "2023-05"
        for group in folds.values():
            assert len(group) == 5
            assert sum(int(r["n_oof"]) for r in group) == 2725
    coverage = {(r["stage"], r["kind"]): r for r in rows("slack", "coverage")}
    assert coverage["train", "strict"]["n"] == "809"
    assert coverage["test", "strict"]["known"] == "903"


def test_publish_aggregate_outputs_only():
    forbidden = {
        "fund",
        "xml",
        "id",
        "cnpj",
        "cpf",
        "rule_id",
        "score",
        "y",
        "cedente",
        "clause",
    }
    for csv_file in (LAB / "results").rglob("*.csv"):
        with csv_file.open(encoding="utf-8") as stream:
            assert not forbidden.intersection(next(csv.reader(stream)))
    manifest = json.loads((LAB / "inputs.json").read_text())
    assert len(manifest) == 44
    for name in manifest:
        path = Path(name)
        assert not path.is_absolute() and ".." not in path.parts
        assert path.suffix in (".csv", ".json", ".txt")
        assert "scores" not in name and "results" not in name


def test_archive_rejects_modified_inputs(tmp_path):
    manifest = json.loads((LAB / "inputs.json").read_text())
    name = next(iter(manifest))
    path = tmp_path / "bad.zip"
    with ZipFile(path, "w") as archive:
        archive.writestr(name, b"x" * manifest[name]["bytes"])
        archive.writestr("../unexpected.py", b"never run")
    with unittest.TestCase().assertRaisesRegex(ValueError, "digest mismatch"):
        replay.stage_inputs(path, tmp_path)
    assert not (tmp_path / name).exists()


def test_offline_dashboard_matches_aggregates():
    subprocess.run(
        [sys.executable, str(LAB / "build_dashboard.py"), "--check"], check=True
    )
    html = (LAB / "index.html").read_text(encoding="utf-8")
    assert "<script src=" not in html and "fetch(" not in html
