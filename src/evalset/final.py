"""The final facts and the warehouse, from the winner of the benchmark. No network, no new call.

    python -m src.evalset.final store/benchmark store/final

The facts are the text run that was scored, built again from its saved replies. A new run would give other answers,
because the models have no seed, and nobody would have measured them. It writes:

    facts/              the settings and the saved replies of the run, and the output files of --recheck
    ledger.json         the entries of the benchmark ledger that paid these replies
    quality.csv         1 row for each company and table: how good the data is, and when not to trust it
    warehouse.duckdb    built by src.warehouse.build from facts/
    README.md           names the benchmark directory on its line "Written by". check_rebuild.py reads it there

The same input gives the same bytes. Everything is built in a temporary directory first, so a run that is refused
changes nothing. check_rebuild.py builds it again and compares.

Exit code: 0 done, 1 refused, 2 wrong arguments.
"""
from __future__ import annotations

import argparse
import csv
import io
import os
import re
import shutil
import sys
import tempfile
from collections import Counter
from contextlib import redirect_stdout
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Optional

from src.benchmark import check_winner
from src.benchmark.check_cost import LEDGER, _call
from src.benchmark.check_order import RULES, RUNS_DIR, runs_dir
from src.benchmark.score import PRICES, SCORES, WINNER, Benchmark, Run, rates, rounded
from src.extraction_v2 import cli
from src.extraction_v2.check import LISTS
from src.extraction_v2.writer import RUNS, SETTINGS, read_json, write_json, write_text
from src.warehouse import build as warehouse

FACTS, WAREHOUSE, QUALITY, README = "facts", "warehouse.duckdb", "quality.csv", "README.md"
NAMES = (FACTS, LEDGER, QUALITY, README, WAREHOUSE)
COLUMNS = ("cd_cvm", "company", "table", "gold", "records", "pairs", "wrong", "missing", "f1", "note")
DOUBT = "Do not trust: "
PICTURES = f"{DOUBT}the tables of the filing are pictures, so there is no gold and no record"
WEAK = Fraction(1, 2)  # a table of a company with this F1 or a lower one is not to be trusted


class Refused(Exception):
    """The final files cannot be built from this benchmark."""


def files(directory: Path) -> dict[str, Path]:
    return {str(path.relative_to(directory)): path for path in sorted(directory.rglob("*")) if path.is_file()}


def make_facts(run: Run, facts: Path, store: Path) -> None:
    """Copy the replies, build the output files again, and compare them with the files that were scored."""
    shutil.copytree(run.directory / RUNS, facts / RUNS)
    shutil.copyfile(run.directory / SETTINGS, facts / SETTINGS)
    with redirect_stdout(io.StringIO()):
        code = cli.main(["--recheck", "--out", str(facts), "--store", str(store)])
    if code:
        raise Refused(f"--recheck of the replies of {run.directory} stopped with exit code {code}")
    scored = {name: path for name, path in files(run.directory).items() if name not in (PRICES, SCORES)}
    built = files(facts)
    if different := [name for name in sorted(scored.keys() | built.keys()) if name not in scored or name not in built
                     or scored[name].read_bytes() != built[name].read_bytes()]:
        raise Refused(f"not the same as in the run that was scored: {', '.join(different)}")


def make_ledger(run: Run, benchmark: Path, cost: str) -> dict:
    """The entries of the benchmark ledger that are calls of this run. The other runs of the model stay out."""
    wanted, entries = Counter(_call(call, "cost_basis") for call in run.calls), []
    for entry in read_json(benchmark / LEDGER)["calls"]:
        if wanted[_call(entry, "basis")] > 0:
            wanted[_call(entry, "basis")] -= 1
            entries.append(entry)
    total = sum((Decimal(entry["cost_usd"]) for entry in entries), Decimal(0))
    if left := wanted.total():
        raise Refused(f"{left} calls of {run.directory} are not in the ledger of the benchmark")
    if total != Decimal(cost):
        raise Refused(f"the entries of the ledger add up to US$ {total}, and {SCORES} says US$ {cost}")
    return {"version": 1, "total_usd": format(total, "f"), "calls": entries, "reservations": {}}


def make_quality(bench: Benchmark, scores: dict, report: dict) -> list[dict]:
    rows = []
    for one in report["companies"]:
        code = one["cd_cvm"]
        found = scores["by_company"][str(code)]
        for table in LISTS:
            pairs, wrong, missing = (found[table][name] for name in ("tp", "fp", "fn"))
            gold, records, failed = len(bench.gold.items(code, table)), one["kept"][table], found["status"] != "done"
            if gold != pairs + missing:
                raise Refused(f"company {code}, {table}: the gold has {gold} items, and {SCORES} has {pairs + missing}")
            f1, note = rates(pairs, wrong, missing, failed)["f1"], ""
            if failed:
                note = f"{DOUBT}the run of this company ended as {found['status']}"
            elif not pairs + wrong + missing:
                f1 = None  # the rule gives 1 here, but nothing was measured
                if bench.gold.pictures(code, table):
                    note = PICTURES
                elif records:
                    note = "Not measured: the gold has no item, and every record is on its set-aside list"
                else:
                    note = "Empty: the gold has no item and the run gave no record"
            elif f1 <= WEAK:
                note = f"{DOUBT}F1 is {rounded(f1)} (wrong records: {wrong}, missing items: {missing})"
            rows.append(dict(zip(COLUMNS, (code, one["name"], table, gold, records, pairs, wrong, missing,
                                           rounded(f1), note))))
    return rows


def as_csv(rows: list[dict]) -> str:
    text = io.StringIO()
    writer = csv.DictWriter(text, COLUMNS, lineterminator="\n")
    writer.writeheader()
    writer.writerows(rows)
    return text.getvalue()


def source(readme: str) -> str:
    """The name of the benchmark directory that a README of make_readme names."""
    found = re.search(r"^Written by `python -m src\.evalset\.final store/(\w+) store/final`", readme, re.M)
    if not found:
        raise Refused(f"{README} does not name the benchmark directory")
    return found[1]


def make_readme(runs: str, winner: dict, scores: dict, ledger: dict, rows: list[dict], facts: Path) -> str:
    counts = {path.stem: path.read_bytes().count(b"\n") for path in sorted(facts.glob("*.jsonl"))}
    weak = [f"- {row['company']} ({row['cd_cvm']}), {row['table']}: {row['note'].removeprefix(DOUBT)}"
            for row in rows if row["note"].startswith(DOUBT)]
    measured = [f"| {table} | {one['precision']} | {one['recall']} | {one['f1']} |"
                for table, one in scores["tables"].items()]
    title = Path(RULES[runs]).stem.removeprefix("BENCHMARK_ROUND").lower()
    changed = [
        "`src/warehouse` changed after the benchmark (the storage setting only), so its git tree is not the one that",
        "the rule of `docs/BENCHMARK_ROUND1.md` names, and every step of `src.benchmark.run` but `report` refuses",
        "to start. The scores do not read the warehouse, and `check_winner` and `check_cost` still pass.",
    ] if runs == RUNS_DIR else []
    return "\n".join([
        f"# Final facts and warehouse of round {title}", "",
        f"Written by `python -m src.evalset.final {runs} store/final`. Do not edit these files by hand.", "",
        f"The facts are the text run of the winner of the benchmark, {winner['winner']} (`{winner['model']}`): the run",
        "that was scored, built again from its saved replies. No new call was made, because a new run gives other",
        f"answers. `{LEDGER}` holds the {len(ledger['calls'])} entries of the benchmark ledger that paid these",
        f"replies, US$ {ledger['total_usd']}. This is not a new spend: do not add it to the cost of the benchmark.", "",
        "| File | What it is |", "| --- | --- |",
        f"| `{FACTS}/` | the saved replies (`{RUNS}/`), and the records that the check accepted, 1 file per table |",
        f"| `{WAREHOUSE}` | the DuckDB file, built from `{FACTS}/` |",
        f"| `{QUALITY}` | for each company and table: how good the data is, and when not to trust it |",
        f"| `{LEDGER}` | what the replies cost |", "",
        "Rows: " + ", ".join(f"{table} {count}" for table, count in counts.items()) + ".", "",
        f"## Quality: score {scores['score']}, averages of {scores['companies']} companies", "",
        "| Table | Precision | Recall | F1 |", "| --- | --- | --- | --- |", *measured, "",
        f"Look at `{QUALITY}` before you use a company. `records` can be more than `pairs` plus `wrong`: a record on",
        "the set-aside list of the gold is not scored, and a covenant that is printed twice counts once.", "",
        "Do not trust these tables (F1 at or under 0.5, or no gold):", "", *(weak or ["- none"]), "",
        "## Build again", "",
        "`python -m src.evalset.check_rebuild store/final` builds everything again and compares the bytes. Use the",
        "DuckDB version of `requirements.txt`: another version can write other bytes.", *changed, ""])


def make(benchmark: Path, out: Path) -> None:
    """Build every final file in the empty directory `out`."""
    if not (benchmark / WINNER).is_file():
        raise Refused(f"{benchmark} has no {WINNER}")
    if check_winner.main([str(benchmark)]):
        raise Refused(f"check_winner does not pass on {benchmark}")
    winner, bench = read_json(benchmark / WINNER), Benchmark(benchmark)
    if winner["winner"] is None:
        raise Refused(f"the benchmark has no winner: {winner['reason']}")
    run, facts = bench.run(winner["winner"]), out / FACTS
    scores = read_json(run.directory / SCORES)
    make_facts(run, facts, bench.directory.parent)
    ledger = make_ledger(run, benchmark, scores["cost_usd"])
    rows = make_quality(bench, scores, read_json(facts / "report.json"))
    write_json(out / LEDGER, ledger)
    write_text(out / QUALITY, as_csv(rows))
    write_text(out / README, make_readme(runs_dir(benchmark), winner, scores, ledger, rows, facts))
    if warehouse.main(["--facts", str(facts), "--out", str(out / WAREHOUSE), "--check"]):
        raise Refused("the warehouse was not built")


def final(benchmark: Path, out: Path) -> None:
    if out.exists() and (other := sorted({path.name for path in out.iterdir()} - set(NAMES))):
        raise Refused(f"{out} holds other files: {', '.join(other)}")
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=".final-") as work:
        fresh, old = Path(work) / "new", Path(work) / "old"
        fresh.mkdir()
        make(benchmark, fresh)
        if out.exists():
            os.replace(out, old)
        os.replace(fresh, out)


def main(arguments: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m src.evalset.final", description=__doc__.split("\n")[0])
    parser.add_argument("benchmark", type=Path, help="the directory of a round, beside gold/ and pages/")
    parser.add_argument("out", type=Path, help="the directory store/final")
    given = parser.parse_args(arguments)
    try:
        final(given.benchmark, given.out)
    except (Refused, OSError, ValueError, KeyError) as error:
        print(f"stopped: {type(error).__name__}: {error}", file=sys.stderr)
        return 1
    print(f"wrote {given.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
