"""src.evalset.final and check_rebuild on an invented benchmark, from tests/fixtures/extraction_v2. No network."""
from __future__ import annotations

import csv
import json
import re
import shutil
from pathlib import Path

import pytest

from src.benchmark.check_cost import main as check_cost
from src.benchmark.check_gold import PAIRED
from src.benchmark.score import Benchmark, as_text
from src.evalset.check_rebuild import main as check_rebuild
from src.evalset.final import files, main as final
from src.extraction_v2.cli import main as extract
from tests.fixtures.extraction_v2 import make

BENCHMARK = Path(__file__).parent / "fixtures" / "benchmark"
ONE, TWO = make.COMPANY, make.EMPTY


def score(benchmark):
    for name, content in Benchmark(benchmark).build(vision=False).items():
        (benchmark / name).write_text(as_text(content), encoding="utf-8")


def pairing(record, table):
    return {name: record[name] for name in PAIRED[table]}


@pytest.fixture
def store(tmp_path):
    """T1 and T2 have the same replies, so T1 wins. The gold of company ONE is what they say, but only 2 of the 4 debt
    lines are right. The debt lines of company TWO are pictures."""
    store = tmp_path / "store"
    shutil.copytree(make.HERE / "store", store)
    shutil.copytree(BENCHMARK / "gold", store / "gold")
    (tmp_path / "docs").mkdir()
    rule = re.sub("TREE_[ABC]", "a" * 7, (BENCHMARK / "RULE.md").read_text())
    (tmp_path / "docs" / "BENCHMARK_ROUND1.md").write_text(rule)
    benchmark, entries = store / "benchmark", []
    for name, model in (("T1", "invented/one"), ("T2", "invented/two")):
        out = benchmark / f"text-{name}"
        (out / "runs").mkdir(parents=True)
        for path in [make.HERE / "settings.json", *(make.HERE / "runs").glob("*.json")]:
            text = path.read_text(encoding="utf-8").replace("invented/model-1-20260101", f"{model}-0101")
            (out / path.relative_to(make.HERE)).write_text(text.replace("invented/model-1", model), encoding="utf-8")
        assert extract(["--recheck", "--out", str(out), "--store", str(store)]) == 0
        for path in sorted((out / "runs").glob("*.json")):
            entries += [{"time": "t", "method": call["method"], "model": model, "input_tokens": call["input_tokens"],
                         "output_tokens": call["output_tokens"], "cost_usd": call["cost_usd"], "worst_usd": "1",
                         "basis": call["cost_basis"]} for call in json.loads(path.read_text())["calls"]]
    # Another run of the winner, with vision for example. It is not a cost of the final facts.
    entries.append({**entries[0], "input_tokens": 7, "cost_usd": "0.5"})
    (benchmark / "ledger.json").write_text(json.dumps({"calls": entries}))
    shutil.copyfile(BENCHMARK / "prices.json", benchmark / "prices.json")

    gold = {"cd_cvm": ONE}
    for table in PAIRED:
        lines = (benchmark / "text-T1" / f"{table}.jsonl").read_text(encoding="utf-8").splitlines()
        gold[f"{table}s"] = [{"pairing": pairing(json.loads(line), table), "item": {"period_label": ""}}
                             for line in lines]
    assert len(gold["debt_lines"]) == 4
    for at in (0, 1):
        gold["debt_lines"][at]["pairing"]["amount_brl"] = f"{at + 1}"
    settled = store / "gold" / "settled"
    (settled / f"{ONE}.json").write_text(json.dumps(gold))
    (settled / "set_aside.json").write_text("[]")
    (settled / "picture_facts.json").write_text(json.dumps(
        [{"cd_cvm": TWO, "table": "debt_line", "pairing": {"amount_brl": "5", "indexer": "CDI"}}]))
    score(benchmark)
    return store


@pytest.fixture
def built(store):
    assert final([str(store / "benchmark"), str(store / "final")]) == 0
    return store / "final"


def content(directory):
    return {name: path.read_bytes() for name, path in files(directory).items()}


def test_the_build_is_the_same_twice_and_the_check_passes(store, built):
    before = content(built)
    assert {"README.md", "ledger.json", "quality.csv", "warehouse.duckdb", "facts/debt_line.jsonl"} <= set(before)
    assert final([str(store / "benchmark"), str(built)]) == 0
    assert content(built) == before
    assert check_rebuild([str(built)]) == 0
    assert {path.name for path in store.iterdir()} == {"benchmark", "final", "gold", "pages", "universe_round1.csv"}


def test_the_ledger_has_only_the_calls_of_the_facts(built):
    ledger = json.loads((built / "ledger.json").read_text())
    assert (ledger["total_usd"], len(ledger["calls"])) == ("0.014", 2)
    assert check_cost([str(built), "--cap", "0.014"]) == 0


def test_the_quality_file_says_what_not_to_trust(built):
    with open(built / "quality.csv", encoding="utf-8", newline="") as handle:
        rows = {(int(row["cd_cvm"]), row["table"]): row for row in csv.DictReader(handle)}
    assert len(rows) == 6
    weak = rows[ONE, "debt_line"]
    assert [weak[name] for name in ("gold", "records", "pairs", "wrong", "missing", "f1")] == [
        "4", "4", "2", "2", "2", "0.500"]
    assert weak["note"].startswith("Do not trust: F1 is 0.500")
    assert (rows[ONE, "covenant"]["f1"], rows[ONE, "covenant"]["note"]) == ("1.000", "")
    assert rows[TWO, "debt_line"]["f1"] == "" and "pictures" in rows[TWO, "debt_line"]["note"]
    assert rows[TWO, "covenant"]["f1"] == "" and rows[TWO, "covenant"]["note"].startswith("Empty")
    readme = (built / "README.md").read_text(encoding="utf-8")
    assert "(900101), debt_line: F1 is 0.500" in readme and "(900102), debt_line: the tables" in readme


@pytest.mark.parametrize("name", [
    "facts/debt_line.jsonl", "facts/runs/900101.json", "warehouse.duckdb", "quality.csv", "ledger.json", "README.md"])
def test_a_changed_or_missing_file_is_found(built, capsys, name):
    path = built / name
    path.write_bytes(path.read_bytes() + b"\n")
    assert check_rebuild([str(built)]) == 1
    assert f"error: {name}: not" in capsys.readouterr().err
    path.unlink()
    assert check_rebuild([str(built)]) == 1
    assert f"error: {name}: no such file" in capsys.readouterr().err


def test_a_changed_fact_also_changes_the_warehouse(built, capsys):
    path = built / "facts" / "debt_line.jsonl"
    path.write_text("".join(path.read_text(encoding="utf-8").splitlines(keepends=True)[1:]), encoding="utf-8")
    assert check_rebuild([str(built)]) == 1
    error = capsys.readouterr().err
    assert "warehouse.duckdb: not the bytes" in error and "facts/debt_line.jsonl: not what" in error


def test_the_final_directory_can_follow_another_round(store, capsys):
    (store / "benchmark").rename(store / "benchmark_1b")
    docs = store.parent / "docs"
    (docs / "BENCHMARK_ROUND1.md").rename(docs / "BENCHMARK_ROUND1B.md")
    out = store / "final"
    assert final([str(store / "benchmark_1b"), str(out)]) == 0
    assert check_rebuild([str(out)]) == 0
    readme = out / "README.md"
    text = readme.read_text(encoding="utf-8")
    assert text.startswith("# Final facts and warehouse of round 1b\n") and "BENCHMARK_ROUND1.md" not in text
    readme.write_text(text.replace("store/benchmark_1b", "store/benchmark"), encoding="utf-8")
    assert check_rebuild([str(out)]) == 1  # round 1 is not there
    readme.write_text("mine", encoding="utf-8")
    assert check_rebuild([str(out)]) == 1
    assert "README.md does not name the benchmark directory" in capsys.readouterr().err


def test_a_file_that_should_not_be_there(store, built, capsys):
    (built / "notes.txt").write_text("mine")
    assert check_rebuild([str(built)]) == 1
    assert "notes.txt: should not be there" in capsys.readouterr().err
    assert final([str(store / "benchmark"), str(built)]) == 1  # a wrong directory is never replaced
    assert (built / "notes.txt").read_text() == "mine"


def test_no_winner_is_refused(store, capsys):
    benchmark, out = store / "benchmark", store / "final"
    (benchmark / "winner.json").unlink()
    assert final([str(benchmark), str(out)]) == 1
    assert "has no winner.json" in capsys.readouterr().err
    shutil.rmtree(benchmark / "text-T2")  # 1 finished configuration is not enough
    score(benchmark)
    assert final([str(benchmark), str(out)]) == 1
    assert "the benchmark has no winner" in capsys.readouterr().err
    assert not out.exists()


def test_a_winner_that_the_scores_do_not_give_is_refused(store, capsys):
    path = store / "benchmark" / "winner.json"
    path.write_text(path.read_text().replace('"winner": "T1"', '"winner": "T2"'))
    assert final([str(store / "benchmark"), str(store / "final")]) == 1
    assert "check_winner does not pass" in capsys.readouterr().err


def test_a_rebuilt_file_that_differs_is_refused(store, built, capsys):
    before = content(built)
    path = store / "benchmark" / "text-T1" / "covenant.jsonl"
    path.write_text(path.read_text(encoding="utf-8").replace("complied", "waived"), encoding="utf-8")
    score(store / "benchmark")  # the compared fields are the same, so the scores and the winner are too
    assert final([str(store / "benchmark"), str(built)]) == 1
    assert "not the same as in the run that was scored: covenant.jsonl" in capsys.readouterr().err
    assert content(built) == before


def test_a_call_that_is_not_in_the_ledger_is_refused(store, capsys):
    path = store / "benchmark" / "ledger.json"
    path.write_text(json.dumps({"calls": json.loads(path.read_text())["calls"][1:]}))
    assert final([str(store / "benchmark"), str(store / "final")]) == 1
    assert "1 calls of" in capsys.readouterr().err
