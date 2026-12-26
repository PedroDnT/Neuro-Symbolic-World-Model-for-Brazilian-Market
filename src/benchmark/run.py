"""The benchmark in the order of work of its rule, section 7. The rule of store/benchmark is docs/BENCHMARK_ROUND1.md.

    python -m src.benchmark.run store/benchmark --step prices         read the price list, save it when runs can start
    python -m src.benchmark.run store/benchmark --step text           the first attempts of all companies
    python -m src.benchmark.run store/benchmark --step retry          the second attempts
    python -m src.benchmark.run store/benchmark --step score          every scores.json, and winner.json
    python -m src.benchmark.run store/benchmark --step vision         the best 2 models on the page images
    python -m src.benchmark.run store/benchmark --step vision-retry
    python -m src.benchmark.run store/benchmark --step report         the tables of the section "Result", as markdown

Another round has its own directory and rule file: check_order.RULES. A rule can say that its round has no vision runs.

Commit the directory after each step: a paid step starts only when check_order.py passes, and that needs everything
committed. A step that stopped can run again. It asks only the companies that have no end yet, and it reads their state
from the saved runs. After the vision runs, run the step score again: it adds their scores and cannot change the winner.

--only T1 T2      only these configurations
--dry-run         print what would be asked, and the most that it can cost. No request, no file. Before the step
                  prices it needs --prices FILE
--unfinished      go on although an earlier configuration still has companies with no end. It is then not finished

src/extraction_v2 makes the calls and saves the replies. It skips a company that is done, and it asks a failed one
again each time. This file adds the limits on attempts, the wait, and the stop when a reply names another model.

Exit code: 0 done, 1 refused or stopped, 2 wrong arguments.
"""
from __future__ import annotations

import argparse
import fcntl
import os
import signal
import subprocess
import sys
import time
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable, Optional

from src.benchmark import check_gold, check_order
from src.benchmark.check_cost import LEDGER
from src.benchmark.check_order import RULES, GitError, History, runs_dir
from src.benchmark.check_winner import differences
from src.benchmark.score import (
    PRICES, SCORES, WINNER, Benchmark, Rule, Run, as_text, kind, models_out, operations, read_rule,
)
from src.extraction_v2.check import CHECK_VERSION, LISTS
from src.extraction_v2.cli import _only_writer, make_settings, worst_case
from src.extraction_v2.cost import Prices
from src.extraction_v2.writer import RUNS, SETTINGS, Store, read_json, run_path, write_json, write_text
from src.pages.images import image_path

# US$ for all the runs of a round, as its rule says
CAPS = {"store/benchmark": "8", "store/benchmark_1b": "5"}
EFFORT = "low"
WAIT_SECONDS = 60
KEY = "OPENROUTER_API_KEY"
COMMANDS = "commands.json"  # when each command ran: the time that the report gives
PINNED = ("src/extraction_v2", "src/warehouse", "store/pages")
GOLD = "store/gold"
STEPS = ("prices", "text", "retry", "score", "vision", "vision-retry", "report")
# (arguments of src.extraction_v2, a question "must it stop now?") -> exit code
Start = Callable[[list[str], Callable[[], bool]], int]


class Refused(Exception):
    """The step does not start, or it stops here."""


def start(arguments: list[str], must_stop: Callable[[], bool]) -> int:
    """Run the extraction command. To stop it, send Ctrl-C: the calls in progress end and are saved."""
    environment = dict(os.environ)
    if not environment.get(KEY, "").strip():
        environment[KEY] = "proxy-injected"  # the network proxy adds the real one
    # A background job can start with Ctrl-C ignored, and the child would inherit that.
    signal.signal(signal.SIGINT, signal.default_int_handler)
    process = subprocess.Popen([sys.executable, "-m", "src.extraction_v2", *arguments], cwd=check_order.ROOT,
                               env=environment)
    told = interrupted = False
    while True:
        try:
            code = process.wait(timeout=2)
            return 3 if interrupted else code
        except subprocess.TimeoutExpired:
            if not told and must_stop():
                told = True
                process.send_signal(signal.SIGINT)
        except KeyboardInterrupt:  # the terminal sends it to the child too
            interrupted = told = True


def problems(root: Path, runs: str, rule: Rule, paid: bool) -> list[str]:
    """What is not as the rule says. Empty when a step can start."""
    found = check_order.check(root, runs)[0] if paid else []
    if check_gold.main([str(root / GOLD)]):
        found.append(f"check_gold does not pass on {GOLD}")
    history = History(root)
    changed = history._git("status", "--porcelain", "--untracked-files=all", "--", GOLD, *PINNED)
    found += [f"not committed: {line[3:]}" for line in changed.splitlines()]
    if not history._git("ls-tree", "HEAD", "--", f"{GOLD}/settled").strip():
        found.append(f"{GOLD}/settled is not committed")
    for path in PINNED:
        tree = history._git("rev-parse", f"HEAD:{path}").strip()
        if path not in rule.trees or not tree.startswith(rule.trees[path]):
            found.append(f"{path} is git tree {tree[:12]}, and the rule names {rule.trees.get(path)}")
    version = make_settings("", "text", None, EFFORT)["prompt_version"]
    if (version, CHECK_VERSION) != (rule.instructions, rule.check_version):
        found.append(f"the code has the instructions {version} and check version {CHECK_VERSION}, "
                     f"and the rule names {rule.instructions} and {rule.check_version}")
    return found


class Runner:
    def __init__(self, directory: Path, options: argparse.Namespace, start: Start, sleep: Callable[[float], Any]):
        self.directory, self.root = directory, directory.parents[1]
        self.options, self.start, self.sleep = options, start, sleep
        self.runs = runs_dir(directory)
        self.rule, self.store = read_rule(self.root, self.runs), Store(self.root / "store")

    # --- prices ---

    def prices(self) -> None:
        """Section 1 of the rule, "When prices change"."""
        dry = self.options.dry_run
        if not dry and any(self.directory.glob(f"*/{RUNS}")):
            raise Refused("the first run has started: its price list stays")
        prices = self._dry_prices() if dry else Prices.fetch()
        out = models_out(self.rule, prices)
        worst = {reader: {name: self._worst(name, reader, codes, prices) for name in self.rule.models
                          if name not in out}
                 for reader, codes in (("text", list(self.store.companies)), ("vision", self.rule.vision))}
        total = sum(worst["text"].values()) + sum(sorted(worst["vision"].values())[-2:])
        for name, model in self.rule.models.items():
            vision = f", of vision US$ {worst['vision'][name]:.4f}" if self.rule.vision and name not in out else ""
            print(f"{name} {model}: "
                  + (out[name] if name in out else f"worst case of text US$ {worst['text'][name]:.4f}{vision}"))
        more = " and the 2 most expensive vision runs" if self.rule.vision else ""
        print(f"worst case of all text runs{more}: US$ {total:.4f}, cap US$ {CAPS[self.runs]}")
        # Nothing is saved then: a file here would be "the first run", and a changed rule must come before it.
        if len(out) > 1:
            raise Refused(f"{len(out)} models are out: no run starts, and the owner decides")
        if total > Decimal(CAPS[self.runs]):
            raise Refused("the worst case is above the cap: no run starts, and the owner decides")
        if not dry:
            prices.save(self.directory / PRICES)
            print(f"saved {self.directory / PRICES}")

    def _dry_prices(self) -> Prices:
        if self.options.prices:
            return Prices.load(self.options.prices)
        if (self.directory / PRICES).exists():
            return Prices.load(self.directory / PRICES)
        raise Refused(f"a dry run makes no request, and there is no {PRICES} yet: give --prices FILE")

    def _worst(self, name: str, reader: str, companies: list[int], prices: Prices) -> Decimal:
        settings = make_settings(self.rule.models[name], reader, None, EFFORT)
        return sum((worst_case(self.store.companies[code], self.store, settings, prices) for code in companies),
                   Decimal(0))

    # --- the paid steps ---

    def ask(self, step: str) -> None:
        """The first or the second attempts of the text or the vision runs, 1 configuration after the other."""
        reader, second = step.split("-")[0].replace("retry", "text"), step.endswith("retry")
        bench = Benchmark(self.directory, self._dry_prices() if self.options.dry_run else None)
        names = [name for name in self.rule.models if name not in bench.out]
        order = [("text", name, again) for again in (False, True) for name in names]
        if reader == "vision":
            order += [("vision", name, again) for again in (False, True) for name in self._best(bench)]
        elif any(bench.run(name, "vision").attempts for name in self.rule.models):
            raise Refused("the vision runs have started, so the text runs are closed")
        if unknown := set(self.options.only or ()) - {name for one, name, _ in order if one == reader}:
            raise Refused(f"not in this step: {', '.join(sorted(unknown))}")
        for at, (one, name, again) in enumerate(order):
            if (one, again) != (reader, second) or (self.options.only and name not in self.options.only):
                continue
            left = [f"{before}-{other}" for before, other, repeated in order[:at]
                    if self._todo(bench.run(other, before), repeated)]
            if left and not self.options.unfinished and not self.options.dry_run:
                raise Refused(f"before {one}-{name}, these come first: {', '.join(dict.fromkeys(left))}")
            self._configuration(bench, name, reader, second)

    def _best(self, bench: Benchmark) -> list[str]:
        path = self.directory / WINNER
        if not path.exists() or read_json(path) != bench.build(vision=False)[WINNER]:
            raise Refused(f"{WINNER} is missing or not what the runs give: run the step score first")
        return read_json(path)["vision"]

    @staticmethod
    def _todo(run: Run, second: bool) -> list[int]:
        return [code for code in run.open() if (run.outcome(code) == "retry") == second]

    def _configuration(self, bench: Benchmark, name: str, reader: str, second: bool) -> None:
        run = bench.run(name, reader)
        title = run.directory.name
        if self.options.dry_run:
            codes = self._todo(run, second)
            worst = self._worst(name, reader, codes, bench.prices)
            print(f"{title}: {len(codes)} companies, worst case US$ {worst:.4f}: {' '.join(map(str, codes))}")
            return
        while True:
            self._repair(run)
            run = bench.run(name, reader)
            if not (codes := self._todo(run, second)):
                break
            if reader == "vision":
                self._need_images(codes)
            before = {code: len(run.attempts[code]) for code in codes}
            if any(runs and kind(runs[-1]) == "unbilled" for runs in map(run.attempts.get, codes)):
                print(f"{title}: a call was not billed. Waiting {WAIT_SECONDS} seconds", flush=True)
                self.sleep(WAIT_SECONDS)
            print(f"{title}: asking {len(codes)} companies", flush=True)
            code = self._command(run, codes, "second" if second else "first", lambda: _stopped(bench, name, reader))
            run = bench.run(name, reader)
            if reason := run.stopped():
                print(f"{title}: stopped and not finished: {reason}")
                return
            if code not in (0, 1):
                raise Refused(f"{title}: the extraction command stopped with exit code {code}. Its message is above")
            if any(len(run.attempts[one]) <= count for one, count in before.items()):
                raise Refused(f"{title}: the extraction command ended and left companies without a run")
            if len(codes) > 1 and all(kind(run.attempts[one][-1]) == "unbilled" for one in codes):
                raise Refused(f"{title}: no call of {len(codes)} companies was accepted. Look at the cause, because "
                              f"each one can be tried again only a few times: {run.attempts[codes[0]][-1]['error']}")
        print(f"{title}: nothing left to ask in this step")

    def _repair(self, run: Run) -> None:
        """A process that was killed during the second call leaves a good first reply with the status "running". The
        rule: what the first reply proved counts. So the run gets the status that Ctrl-C at this moment gives."""
        for code in run.companies:
            if run.outcome(code) == "cut":
                saved = {**run.attempts[code][-1], "status": "ok", "error": None,
                         "retry_error": "the process was killed before the run ended"}
                write_json(run_path(run.directory, code), saved)
                print(f"{run.directory.name}: {code} has a good first reply and was cut later. It is now final")

    def _need_images(self, codes: list[int]) -> None:
        missing = [path for code in codes for page in self.store.page_records(code)
                   if not (path := image_path(code, str(page["id_doc"]), page["page"])).is_file()]
        if missing:
            raise Refused(f"{len(missing)} page images are missing, first {missing[0]}. Build them with "
                          "python -m src.pages.images, or set ROUND1_CACHE to the cache that has them")

    def _command(self, run: Run, codes: list[int], attempt: str, must_stop: Callable[[], bool]) -> int:
        reader = run.directory.name.split("-")[0]
        path = self.directory / COMMANDS
        log = read_json(path) if path.exists() else []
        log.append({"configuration": run.directory.name, "attempt": attempt, "companies": codes,
                    "started_at": _now(), "ended_at": None, "exit_code": None})
        write_json(path, log)
        try:
            code = self.start([*map(str, codes), "--model", run.model, "--reader", reader, "--effort", EFFORT,
                               "--out", str(run.directory), "--store", str(self.store.directory),
                               "--ledger", str(self.directory / LEDGER), "--cap", CAPS[self.runs]], must_stop)
        finally:
            self.clear_lock()
        log[-1] |= {"ended_at": _now(), "exit_code": code}
        write_json(path, log)
        return code

    def clear_lock(self) -> None:
        """Remove the lock file of the ledger, which the ledger leaves behind. Refuse when a process holds it."""
        path = self.directory / f"{LEDGER}.lock"
        if path.exists():
            with open(path, "a") as file:
                try:
                    fcntl.flock(file, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    raise Refused(f"another process uses {path}") from None
                path.unlink()

    # --- the scores ---

    def score(self) -> None:
        bench = Benchmark(self.directory)
        for name in self.rule.models:
            for reader in ("text", "vision"):
                self._repair(bench.run(name, reader))
        still = [f"text-{name}" for name in self.rule.models if name not in bench.out and bench.run(name).open()]
        if still and not self.options.unfinished:
            raise Refused(f"companies have no end yet in {', '.join(still)}: run the steps text and retry")
        for path in sorted(self.directory.glob(f"*/{SETTINGS}")):
            if self.start(["--recheck", "--out", str(path.parent), "--store", str(self.store.directory)],
                          lambda: False):
                raise Refused(f"the check of {path.parent} did not end well")
        files = bench.build()
        saved = self.directory / WINNER
        if any(self.directory.glob(f"vision-*/{RUNS}")) and read_json(saved) != files[WINNER]:
            raise Refused(f"{WINNER} would change after the vision runs started: the gold or a text run was changed")
        for name, content in files.items():
            write_text(self.directory / name, as_text(content))
            print(f"wrote {self.directory / name}")
        print(files[WINNER]["reason"])

    def report(self) -> None:
        wrong, _ = differences(self.directory)
        if wrong:
            raise Refused(f"{'; '.join(wrong)}. Run the step score first")
        print(report(Benchmark(self.directory)))


def _stopped(bench: Benchmark, name: str, reader: str) -> bool:
    try:
        return bench.run(name, reader).stopped() is not None
    except (OSError, ValueError):  # a file is just being replaced: the next look is in 2 seconds
        return False


def _now() -> str:
    return f"{datetime.now(timezone.utc):%Y-%m-%dT%H:%M:%SZ}"


# --- the report ----------------------------------------------------------------------------------


def _table(heads: list[str], rows: list[list[Any]]) -> str:
    lines = [heads, ["---"] * len(heads), *rows]
    return "\n".join(f"| {' | '.join('n/a' if cell is None else str(cell) for cell in line)} |" for line in lines)


def _minutes(directory: Path, name: str) -> str:
    """The time of the commands of 1 configuration, without the time between them."""
    path = directory / COMMANDS
    mine = [one for one in (read_json(path) if path.exists() else []) if one["configuration"] == name]
    ended = [one for one in mine if one["ended_at"]]
    seconds = sum((datetime.fromisoformat(one["ended_at"]) - datetime.fromisoformat(one["started_at"])).total_seconds()
                  for one in ended)
    cut = f", and {len(mine) - len(ended)} commands that were killed" if len(ended) < len(mine) else ""
    return f"{seconds / 60:.1f} min{cut}"


def _triple(one: dict) -> str:
    return " / ".join("n/a" if one[name] is None else one[name] for name in ("precision", "recall", "f1"))


def _pairs(counts: dict) -> str:
    return ", ".join(f"{name} {count}" for name, count in counts.items()) or "none"


def report(bench: Benchmark) -> str:
    """The tables of the section "Result"."""
    directory, winner = bench.directory, read_json(bench.directory / WINNER)
    order = [one["name"] for one in winner["ranking"]]
    text = {name: read_json(directory / f"text-{name}" / SCORES) for name in order}
    vision = {path.parent.name: read_json(path) for path in sorted(directory.glob(f"vision-*/{SCORES}"))}
    tables, words = list(LISTS), [name.replace("_", " ") for name in LISTS]
    each = {**{f"text-{name}": one for name, one in text.items()}, **vision}
    runs = [bench.run(name, reader) for reader in ("text", "vision") for name in bench.rule.models]
    runs = [run for run in runs if run.attempts]
    parts = [
        f"**Winner: {winner['winner'] or 'none'}**" + (f" (`{winner['model']}`)" if winner["model"] else "")
        + f". {winner['reason']}.",
        "### Scores",
        _table(["Name", "Model", "Score", *(f"F1 {word}" for word in words), "Cost in US$"],
               [[name, f"`{one['model']}`", one["score"], *(one["tables"][table]["f1"] for table in tables),
                 one["cost_usd"]] for name, one in text.items()]
               + [[name, f"`{one['model']}`", f"not finished: {one['reason']}", *["n/a"] * 3, "see below"]
                  for name, one in winner["not_finished"].items()]),
        "### Precision / recall / F1",
        _table(["Run", "How", *words],
               [[name, how, *(_triple(one[key][table]) for table in tables)] for name, one in each.items()
                for how, key in (("average of the companies", "tables"), ("all items together", "all_items"))]),
        "### F1 without empty companies, and precision before the check",
        _table(["Run", *(f"F1 {word} (companies)" for word in words), *(f"before the check, {word}" for word in words)],
               [[name, *("{f1} ({companies})".format(**one["without_empty_companies"][table]) for table in tables),
                 *("{precision} ({pairs} of {items})".format(**one["before_check"][table]) for table in tables)]
                for name, one in each.items()]),
        "### Errors",
        _table(["Run", "Wrong column (debt, buckets)", "Right number, wrong field (debt, buckets)", "Strict sign",
                "Probably another table", "Check stopped", "Dropped items"],
               [[name, *(", ".join(str(one["wrong_records"][table][key]) for table in ("debt_line", "maturity_bucket"))
                         for key in ("wrong_column", "wrong_field")), one["strict_sign"],
                 ", ".join(map(str, one["debt_coverage"]["probably_another_table"])) or "none",
                 ", ".join(map(str, one["check_stopped"])) or "none", _pairs(one["dropped"])]
                for name, one in each.items()]),
        "### Debt coverage: debt lines of the model divided by those of the gold",
        _table(["Company", *each], [[code, *(one["debt_coverage"]["by_company"].get(code, "") for one in each.values())]
                                    for code in map(str, sorted(bench.gold.companies))]),
        "### Cost, time and failures",
        _table(["Run", "Cost in US$", "Time", "Failures", "Hosts"],
               [[run.directory.name, done["cost_usd"], _minutes(directory, run.directory.name),
                 _pairs({key.replace("_", " "): count for key, count in done["failures"].items()}),
                 "; ".join(f"{one['host']} ({one['model']}): {one['replies']}" for one in done["hosts"])]
                for run in runs for done in [operations(run)]]),
        f"All runs together: US$ {sum((run.cost() for run in runs), Decimal(0))}.",
    ]
    if development := bench.rule.development:
        others = [code for code in sorted(bench.gold.companies) if code not in development]
        parts += [
            "### The development companies apart from the others",
            _table(["Run", "Companies", "Score", *(f"P / R / F1 {word}" for word in words)],
                   [[f"text-{name}", f"{title} ({len(codes)})", found["score"],
                     *(_triple(found["tables"][table]) for table in tables)]
                    for name in order for title, codes in (("development", development), ("others", others)) if codes
                    for found in [bench.text_scores(name, codes)]]),
        ]
    if vision:
        parts += [
            "### Vision beside text, on the same companies",
            _table(["Run", "Companies", "Score", *(f"P / R / F1 {word}" for word in words), "State"],
                   [[title, one["companies"], scores["score"], *(_triple(scores["tables"][table]) for table in tables),
                     state] for name, one in vision.items()
                    for title, scores, state in ((name, one, one["not_finished"] or "finished"),
                                                 (name.replace("vision", "text"), one["text_on_the_same_companies"],
                                                  ""))]),
            "### The first reply of the vision runs against the picture facts",
            _table(["Run", "Company", "Table", "TP", "FP", "FN", "P / R / F1"],
                   [[name, code, table.replace("_", " "), found["tp"], found["fp"], found["fn"], _triple(found)]
                    for name, one in vision.items() for code, by_table in one["picture_facts"].items()
                    for table, found in by_table.items()]),
        ]
    failed = [name for name in winner["vision"] if f"vision-{name}" not in vision]
    if failed:
        parts.append(f"No vision result: {', '.join(failed)}.")
    return "\n\n".join(parts)


# --- the command ---------------------------------------------------------------------------------


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m src.benchmark.run", description=__doc__.split("\n")[0])
    parser.add_argument("directory", type=Path, help=f"{' or '.join(RULES)}, beside gold/")
    parser.add_argument("--step", required=True, choices=STEPS)
    parser.add_argument("--only", nargs="+", metavar="T1", help="only these configurations")
    parser.add_argument("--dry-run", action="store_true", help="print what would be asked and its worst-case cost")
    parser.add_argument("--prices", type=Path, metavar="FILE", help="a saved price list, only for --dry-run")
    parser.add_argument("--unfinished", action="store_true", help="go on although companies have no end yet")
    return parser


def main(arguments: Optional[list[str]] = None, *, start: Start = start,
         sleep: Callable[[float], Any] = time.sleep) -> int:
    parser = _parser()
    options = parser.parse_args(arguments)
    step, paid = options.step, options.step not in ("prices", "score", "report")
    if options.prices and not options.dry_run:
        parser.error("--prices is only for --dry-run: the step prices reads the list again")
    if options.dry_run and step in ("score", "report"):
        parser.error(f"the step {step} costs nothing: it has no dry run")
    if options.only and not paid:
        parser.error(f"--only is not for the step {step}")
    directory = options.directory.resolve()
    try:
        runs_dir(directory)
    except ValueError as error:
        parser.error(str(error))
    try:
        runner = Runner(directory, options, start, sleep)
        if step.startswith("vision") and not runner.rule.vision:
            raise Refused(f"{RULES[runner.runs]} says that this round has no vision runs")
        do = {"prices": runner.prices, "score": runner.score, "report": runner.report}.get(
            step, lambda: runner.ask(step))
        if step == "report":
            do()
        elif options.dry_run:
            for problem in problems(runner.root, runner.runs, runner.rule, paid):
                print(f"not ready: {problem}")
            do()
        else:
            directory.mkdir(parents=True, exist_ok=True)
            with _only_writer(directory):
                runner.clear_lock()
                if found := problems(runner.root, runner.runs, runner.rule, paid):
                    raise Refused("\n".join(found))
                do()
    except (Refused, GitError, OSError, ValueError) as error:  # those of the store and the prices are ValueErrors
        print(f"stopped: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
