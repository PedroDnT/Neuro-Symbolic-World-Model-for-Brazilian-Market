"""The scorer, the runner and the 2 checks of the benchmark, on invented data. No network.

Every expected number is worked out by hand from docs/BENCHMARK_ROUND1.md, sections 4 to 7.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
from decimal import Decimal
from fractions import Fraction
from pathlib import Path

import httpx2
import pytest

from src.benchmark import run as runner
from src.benchmark.check_cost import main as check_cost
from src.benchmark.check_order import RULES
from src.benchmark.check_winner import main as check_winner
from src.benchmark.score import Benchmark, ScoreError, choose, compare, make_keys, outcome, rates, read_rule, rounded
from src.extraction_v2 import cli
from src.extraction_v2.cost import Prices
from src.pages.images import image_path
from tests.fixtures.extraction_v2 import make

FIXTURES = Path(__file__).parent / "fixtures" / "benchmark"
ONE, TWO = 900101, 900102  # the companies: the first one has gold items, the second one has none
NAMES = {"T1": "invented/one", "T2": "invented/two", "T3": "invented/three"}
NOTHING = {"debt_lines": [], "maturity_buckets": [], "covenants": []}


# --- pairs and formulas --------------------------------------------------------------------------


def debts(*items):
    return make_keys("debt_line", [{"amount_brl": amount, "indexer": indexer} for amount, indexer in items])


def buckets(*items):
    return make_keys("maturity_bucket", [
        {"amount_basis": basis, "period_basis": "calendar", "from_months": None, "to_months": None,
         "first_year": first, "last_year": last, "amount_brl": amount} for amount, first, last, basis in items])


def covenants(*items):
    names = ("metric", "comparator", "threshold", "level_unit")
    return make_keys("covenant", [dict(zip(names, item)) for item in items])


def f1(part):
    return rounded(rates(*part.counts, failed=part.failed)["f1"])


def test_the_example_of_the_rule():
    part = compare(debts(("100", "CDI"), ("100", "CDI"), ("50", "USD")), debts(("70", "IPCA")),
                   debts(("100", "CDI"), ("50", "EUR"), ("70", "IPCA"), ("30", "CDI")))
    assert part.counts == (1, 2, 2)
    assert rates(*part.counts) == {"precision": Fraction(1, 3), "recall": Fraction(1, 3), "f1": Fraction(1, 3)}
    assert f1(part) == "0.333"


def test_identical_items_need_identical_records():
    gold = debts(("100", "CDI"), ("100", "CDI"))
    assert compare(gold, [], debts(("100.00", "CDI"))).counts == (1, 0, 1)
    assert compare(gold, [], debts(*[("100", "CDI")] * 3)).counts == (2, 1, 0)


def test_a_set_aside_entry_takes_1_record_and_only_after_the_gold():
    aside = debts(("100", "CDI"))
    assert compare(debts(("100", "CDI")), aside, debts(("100", "CDI"))).counts == (1, 0, 0)
    assert compare(debts(("100", "CDI")), aside, debts(*[("100", "CDI")] * 3)).counts == (1, 1, 0)


def test_a_debt_line_has_no_tolerance_and_null_is_equal_only_to_null():
    assert compare(debts(("1000", "CDI")), [], debts(("1001", "CDI"))).counts == (0, 1, 1)
    assert compare(debts((None, "CDI")), [], debts((None, "CDI"))).counts == (1, 0, 0)
    assert compare(debts(("1000", "CDI")), [], debts((None, "CDI"))).counts == (0, 1, 1)


@pytest.mark.parametrize("amount, pairs", [("1010", 1), ("990", 1), ("1010.01", 0), ("989.99", 0)])
def test_a_bucket_is_a_pair_up_to_exactly_1_percent(amount, pairs):
    part = compare(buckets(("1000", 2027, 2027, "carrying")), [], buckets((amount, 2027, 2027, "carrying")))
    assert part.counts == (pairs, 1 - pairs, 1 - pairs)


def test_the_buckets_give_the_largest_number_of_pairs():
    # 1005 is within 1 % of both gold amounts, and 995 only of the first one.
    gold = buckets(("1010", 2027, 2027, "carrying"), ("1000", 2027, 2027, "carrying"))
    records = buckets(("1005", 2027, 2027, "carrying"), ("995", 2027, 2027, "carrying"))
    assert compare(gold, [], records).counts == (2, 0, 0)


@pytest.mark.parametrize("record", [("500", 2028, 2028, "carrying"), ("500", 2028, None, "not_stated"),
                                    ("500", 2029, None, "carrying")])
def test_an_open_end_a_basis_and_a_year_must_be_equal(record):
    assert compare(buckets(("500", 2028, None, "carrying")), [], buckets(record)).counts == (0, 1, 1)


def test_the_same_covenant_counts_once_on_both_sides():
    gold = covenants(*[("other", "<=", "3.5", "times")] * 3)
    assert compare(gold, [], covenants(("other", "<=", "3.50", "times"))).counts == (1, 0, 0)
    assert compare(gold[:1], [], covenants(*[("other", "<=", "3.5", "times")] * 3)).counts == (1, 0, 0)
    assert compare(gold, [], covenants(*[("other", ">=", "3.5", "times")] * 2)).counts == (0, 1, 1)


def test_not_stated_strict_signs_and_units_of_a_covenant_are_different():
    gold = covenants(("cash", "not_stated", "60", "percent"))
    assert compare(gold, [], covenants(("cash", "not_stated", "60", "percent"))).counts == (1, 0, 0)
    for other in (("cash", "<=", "60", "percent"), ("cash", "not_stated", "0.6", "times")):
        assert compare(gold, [], covenants(other)).counts == (0, 1, 1)
    strict, other = covenants(("cash", "<", "3", "times")), covenants(("cash", "<=", "3", "times"))
    assert compare(strict, [], other).counts == (0, 1, 1)


def test_the_formulas():
    assert set(rates(0, 0, 0).values()) == {1}  # to give nothing is right
    assert set(rates(0, 2, 0).values()) == set(rates(0, 0, 2).values()) == {0}
    assert set(rates(0, 0, 0, failed=True).values()) == set(rates(3, 0, 0, failed=True).values()) == {0}
    assert rates(3, 1, 2) == {"precision": Fraction(3, 4), "recall": Fraction(3, 5), "f1": Fraction(2, 3)}


@pytest.mark.parametrize("value, text", [
    ("0.7995", "0.800"), ("0.79949999", "0.799"), ("0.0005", "0.001"), ("0", "0.000"), ("1", "1.000")])
def test_half_goes_up(value, text):
    assert rounded(Fraction(value)) == text


# --- the winner ----------------------------------------------------------------------------------


def result(score, covenant="0.500", cost="1"):
    return {"model": "m", "score": score, "cost_usd": cost, "tables": {"covenant": {"f1": covenant}}}


@pytest.mark.parametrize("second, order", [
    (result("0.901"), ["T2", "T1", "T3"]),
    (result("0.900", covenant="0.501", cost="9"), ["T2", "T1", "T3"]),
    (result("0.900", cost="0.999"), ["T2", "T1", "T3"]),
    (result("0.900", cost="1.00"), ["T1", "T2", "T3"]),
    (result("0.900", covenant="0.499", cost="0"), ["T1", "T2", "T3"]),
])
def test_the_tie_rules(second, order):
    chosen = choose({"T3": result("0.100"), "T2": second, "T1": result("0.900")})
    assert [one["name"] for one in chosen["ranking"]] == order
    assert (chosen["winner"], chosen["vision"]) == (order[0], order[:2])


def test_the_minimum_is_compared_after_the_rounding():
    for value, winner in (("0.7995", "T1"), ("0.7994", None)):
        chosen = choose({"T1": result(rounded(Fraction(value))), "T2": result("0.100")})
        assert (chosen["winner"], chosen["vision"]) == (winner, ["T1", "T2"])


def test_1_finished_configuration_is_not_enough():
    chosen = choose({"T1": result("1.000")})
    assert (chosen["winner"], chosen["vision"]) == (None, [])
    assert "needs 2" in chosen["reason"]


# --- attempts ------------------------------------------------------------------------------------


def saved(event, code=ONE, number=1, model="invented/one", first=None):
    """The file of 1 run of 1 company."""
    call = {"method": "extract", "model": model, "model_reported": f"{model}-0101", "provider": "Host", "error": None,
            "value": first or NOTHING, "cost_usd": "0.01", "cost_basis": "reported", "input_tokens": 10,
            "output_tokens": 1}
    run = {"run_id": f"{code}-{number:04d}", "cd_cvm": code, "id_doc": 1, "status": "ok", "error": None,
           "retry_error": None, "started_at": f"2026-01-01T00:{number // 60:02d}:{number % 60:02d}Z", "calls": [call]}
    if event == "other model":
        call["model_reported"] = "invented/changed"
    elif event == "refused":
        run["status"], call["value"] = "refused", None
    elif event == "killed":
        run["status"] = "running"
    elif event != "ok":  # an error of the call
        run["status"], run["error"] = "failed", event
        call |= {"error": event, "value": None, "model_reported": None, "provider": None}
        if "HTTP 4" in event:
            call |= {"cost_usd": "0", "cost_basis": "not_billed"}
    return run


LIMIT, GONE = "CallFailed: x: HTTP 429: slow down", "CallFailed: x: HTTP 404: no host"
TIMEOUT = "CallFailed: x: timed out"


@pytest.mark.parametrize("events, end", [
    ([], "new"), (["ok"], "done"), (["refused"], "refused"), ([TIMEOUT], "retry"), ([TIMEOUT] * 2, "failed"),
    ([TIMEOUT, "ok"], "done"), ([LIMIT], "new"), ([LIMIT] * 5, "new"), ([LIMIT] * 6, "failed"),
    ([LIMIT, TIMEOUT, LIMIT], "retry"), ([GONE] * 6, "no_host"), (["killed"], "cut"),
])
def test_the_end_of_a_company(events, end):
    assert outcome([saved(event) for event in events]) == end


def test_a_page_that_the_model_refuses_to_read_is_a_refusal():
    run = saved(TIMEOUT)
    run["calls"] = [{"method": "to_markdown", "error": None, "value": None, "cost_basis": "reported"}]
    assert outcome([run]) == "refused"


# --- a repository and a fake extraction command --------------------------------------------------


def git(root, *arguments):
    clean = {name: value for name, value in os.environ.items() if not name.startswith("GIT_")}
    done = subprocess.run(
        ["git", "-c", "commit.gpgsign=false", "-c", "user.name=Test", "-c", "user.email=test@example.com", *arguments],
        cwd=root, capture_output=True, text=True,
        env={**clean, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"})
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


class World:
    """A repository with the invented rule, gold and pages, and a fake of src.extraction_v2."""

    def __init__(self, root, runs="store/benchmark", change=lambda rule: rule):
        self.root, self.out = root, root / runs
        shutil.copytree(make.HERE / "store", root / "store")
        shutil.copytree(FIXTURES / "gold", root / "store" / "gold")
        for name in ("src/extraction_v2/a.py", "src/warehouse/b.py"):
            (root / name).parent.mkdir(parents=True)
            (root / name).write_text("# invented\n")
        git(root, "init", "-q", "-b", "main")
        self.commit()
        rule = (FIXTURES / "RULE.md").read_text().replace(
            "INSTRUCTIONS", cli.make_settings("", "text", None, "low")["prompt_version"])
        for mark, path in zip(("TREE_A", "TREE_B", "TREE_C"), runner.PINNED):
            rule = rule.replace(mark, git(root, "rev-parse", f"HEAD:{path}")[:12])
        (root / "docs").mkdir()
        (root / RULES[runs]).write_text(change(rule))
        self.commit()
        self.events = {}  # (directory, company) -> what happens in each attempt. "ok" when nothing is left
        self.facts = {}  # (directory, company, table) -> records. The gold when there is no entry
        self.first = {}  # directory -> the first reply
        self.asked, self.waits, self.number, self.exit = [], [], 0, None

    def commit(self):
        git(self.root, "add", "-A")
        git(self.root, "commit", "-q", "--allow-empty", "-m", "state")

    def step(self, step, *more, commit=True):
        code = runner.main([str(self.out), "--step", step, *more], start=self.extract, sleep=self.waits.append)
        if commit:
            self.commit()
        return code

    def extract(self, arguments, must_stop):
        out = Path(arguments[arguments.index("--out") + 1])
        if "--recheck" in arguments:
            self.outputs(out)
            return 0
        codes = [int(one) for one in arguments[:arguments.index("--model")]]
        model = arguments[arguments.index("--model") + 1]
        self.asked.append((out.name, codes))
        if self.exit is not None:
            return self.exit
        out.mkdir(parents=True, exist_ok=True)
        (out / "settings.json").write_text(json.dumps({"model": model}))
        (self.out / "ledger.json.lock").touch()  # the real ledger leaves it too
        for code in codes:
            self.number += 1
            events = self.events.get((out.name, code), [])
            run = saved(events.pop(0) if events else "ok", code, self.number, model, self.first.get(out.name))
            path = out / "runs" / f"{code}.json"
            if path.exists():
                old = json.loads(path.read_text())
                (out / "runs" / "previous").mkdir(exist_ok=True)
                path.rename(out / "runs" / "previous" / f"{old['run_id']}.json")
            path.parent.mkdir(exist_ok=True)
            path.write_text(json.dumps(run))
            if must_stop():
                break
        self.outputs(out)
        self.book()
        return 3 if must_stop() else 0

    def book(self):
        calls = [call for path in sorted(self.out.glob("*/runs/**/*.json"))
                 for call in json.loads(path.read_text())["calls"]]
        entries = [{**{name: call[name] for name in ("method", "model", "input_tokens", "output_tokens", "cost_usd")},
                    "basis": call["cost_basis"], "worst_usd": "1"} for call in calls]
        total = sum((Decimal(call["cost_usd"]) for call in calls), Decimal(0))
        (self.out / "ledger.json").write_text(json.dumps(
            {"version": 1, "total_usd": str(total), "calls": entries, "reservations": {}}))

    def outputs(self, out):
        runs = {int(path.stem): json.loads(path.read_text()) for path in sorted((out / "runs").glob("*.json"))}
        rows = {name: [] for name in ("extraction_run", "document", "debt_line", "maturity_bucket", "covenant")}
        for code, run in runs.items():
            rows["extraction_run"].append({"cd_cvm": code, "run_id": run["run_id"], "status": run["status"]})
            rows["document"].append({"cd_cvm": code, "reference_date": "2025-12-31"})
            for table in ("debt_line", "maturity_bucket", "covenant") if run["status"] == "ok" else ():
                rows[table] += [{"cd_cvm": code, **one} for one in
                                self.facts.get((out.name, code, table), self.gold(code, table))]
        for name, ones in rows.items():
            (out / f"{name}.jsonl").write_text("".join(json.dumps(one) + "\n" for one in ones))
        (out / "dropped.json").write_text(json.dumps([{"cd_cvm": ONE, "reason": "no_amount"}] * 2))

    def gold(self, code, table):
        data = json.loads((self.root / "store" / "gold" / "settled" / f"{code}.json").read_text())
        return [one["pairing"] for one in data[f"{table}s"]]

    def read(self, name):
        return json.loads((self.out / name).read_text())


@pytest.fixture
def offline(tmp_path, monkeypatch):
    # The gold here has no readings, so its own check cannot run on it. test_benchmark_gold.py tests that check.
    monkeypatch.setattr(runner.check_gold, "main", lambda arguments: 0)
    monkeypatch.setattr(runner.Prices, "fetch", lambda **_: Prices.load(FIXTURES / "prices.json"))
    monkeypatch.setenv("ROUND1_CACHE", str(tmp_path / "cache"))


@pytest.fixture
def world(offline, tmp_path):
    return World(tmp_path / "repo")


VISION_ROW = "| Empresa Inventada Um (900101) | 3 | It has pages |"
NO_VISION = "| Vision runs | none |"


@pytest.fixture
def second(offline, tmp_path):
    """Round 1b: another directory and rule file, no vision runs, and company ONE is a development company."""
    rows = f"| Option | Value |\n|---|---|\n{NO_VISION}\n| Development companies | {ONE} |"
    return World(tmp_path / "repo", "store/benchmark_1b", lambda rule: rule.replace(VISION_ROW, "").replace(
        "| Option | Value |\n|---|---|", rows))


@pytest.fixture
def scored(world):
    """All text runs, scored. T1 is perfect. T2 has the errors of the example. T3 failed twice for company TWO."""
    world.facts["text-T2", ONE, "debt_line"] = [
        {"amount_brl": amount, "indexer": indexer}
        for amount, indexer in (("100", "CDI"), ("50", "EUR"), ("70", "IPCA"), ("30", "CDI"))]
    world.facts["text-T2", ONE, "covenant"] = [
        {"metric": "net_debt_to_ebitda", "comparator": "<", "threshold": "3.5", "level_unit": "times"}]
    world.events["text-T3", TWO] = [TIMEOUT, TIMEOUT]
    for step in ("prices", "text", "retry", "score"):
        assert world.step(step) == 0
    return world


# --- the scores of whole runs --------------------------------------------------------------------


def test_the_real_rule_can_be_read():
    rule = read_rule(runner.check_order.ROOT)
    assert (list(rule.models), len(set(rule.models.values()))) == (["T1", "T2", "T3", "T4"], 4)
    assert rule.vision == [18660, 24112, 9067, 25003, 22187]
    assert set(runner.PINNED) == set(rule.trees)


def test_the_scores_of_3_configurations(scored):
    perfect, errors, failed = (scored.read(f"text-{name}/scores.json") for name in NAMES)
    assert perfect["score"] == "1.000"
    # Company ONE: debt 1/3, buckets 1, covenants 0 of 2 gold items with 1 wrong record. Company TWO: 1 in each table.
    assert {table: one["f1"] for table, one in errors["tables"].items()} == {
        "debt_line": "0.667", "maturity_bucket": "1.000", "covenant": "0.500"}
    assert errors["score"] == "0.722"  # (2/3 + 1 + 1/2) / 3 = 13/18
    assert errors["by_company"][str(ONE)]["debt_line"] == {"tp": 1, "fp": 2, "fn": 2}
    assert errors["all_items"]["debt_line"]["f1"] == errors["without_empty_companies"]["debt_line"]["f1"] == "0.333"
    # A failed company counts 0 also where its gold is empty.
    assert failed["score"] == "0.500" and failed["by_company"][str(TWO)]["status"] == "failed"
    assert (failed["failures"]["failed_attempts"], failed["cost_usd"]) == (2, "0.03")


def test_the_information_measures(scored):
    errors = scored.read("text-T2/scores.json")
    # (50, EUR) has an amount of the gold, and 30 is in no gold item.
    assert errors["wrong_records"]["debt_line"] == {"wrong_column": 1, "wrong_field": 1}
    assert errors["strict_sign"] == 1 and errors["dropped"] == {"no_amount": 2}
    # 100 + 50 + 70 + 30 = 250 of 250, with F1 0.333
    assert errors["debt_coverage"] == {
        "by_company": {str(ONE): "1.000", str(TWO): None}, "probably_another_table": [ONE]}
    assert errors["hosts"] == [{"host": "Host", "model": "invented/two-0101", "replies": 2}]


def item(amounts, **more):
    return {"page": 1, "quote": "q", "amounts": amounts, "unit": "reais", "unit_as_written": None, **more}


def raw_debt(amounts, indexer, **more):
    return item(amounts, instrument=None, lender=None, stated_rate=None, indexer=indexer, currency="BRL",
                swapped_to_cdi=False) | more


def raw_bucket(amounts, label, first, last, **more):
    return item(amounts, period_label=label, period_basis="calendar", first_year=first, starts_after_first_year=False,
                last_year=last, from_months=None, to_months=None, amount_basis="carrying", includes_leases=False,
                printed_as_outflow=False) | more


FIRST = {
    "debt_lines": [
        raw_debt(["40", "60"], "CDI"), raw_debt(["0,05"], "USD", unit="thousand"),  # 2 pairs
        raw_debt(["100"], "CDI", unit="not_stated"), raw_debt(["1,234"], "CDI"),  # no unit, no number
        raw_debt(["70"], "IPCA"), raw_debt(["33"], "FIXED"), raw_debt(["45"], "CDI")],  # aside, picture, wrong
    "maturity_buckets": [
        raw_bucket(["1.000"], "Circulante", None, None, period_basis="relative", from_months=0, to_months=12),
        raw_bucket(["(2.000)"], "2027", "2027", "2027", printed_as_outflow=True),
        raw_bucket(["500"], "Após 2027", "2027", None, starts_after_first_year=True),
        raw_bucket(["(500)"], "2028 em diante", "2028", None), raw_bucket([], "2027", "2027", "2027")],
    "covenants": [{"page": 1, "quote": "q", "metric": "net_debt_to_ebitda", "metric_as_written": "x",
                   "comparator": "<=", "threshold": "3.50x", "current_level": None, "level_unit": "times", "unit": None,
                   "unit_as_written": None, "test_frequency": "annual", "instrument": None,
                   "compliance_status": "complied"}],
}


def test_the_precision_before_the_check_and_the_picture_facts(world, tmp_path):
    for step in ("prices", "text"):
        assert world.step(step) == 0
    path = world.out / "text-T1" / "runs" / f"{ONE}.json"
    path.write_text(json.dumps({**json.loads(path.read_text()), "calls": saved("ok", first=FIRST)["calls"]}))
    assert world.step("score") == 0
    before = world.read("text-T1/scores.json")["before_check"]
    # Debt: 7 items, 2 of them on the set-aside list. Buckets: 3 pairs, 1 negative amount, 1 with no amount.
    assert before["debt_line"] == {"pairs": 2, "items": 5, "precision": "0.400"}
    assert before["maturity_bucket"] == {"pairs": 3, "items": 5, "precision": "0.600"}
    assert before["covenant"] == {"pairs": 1, "items": 1, "precision": "1.000"}

    image = image_path(ONE, "9001011", 10)
    image.parent.mkdir(parents=True)
    for page in (10, 11, 12):
        (image.parent / f"p{page:04d}.png").touch()
    world.first["vision-T1"] = FIRST
    world.facts["vision-T1", ONE, "covenant"] = []
    assert world.step("vision") == world.step("score") == 0
    vision = world.read("vision-T1/scores.json")
    # Of the pictures (33, FIXED) and (44, CDI) 1 is given. 7 items: 1 pair, 1 set aside, 5 wrong.
    assert vision["picture_facts"][str(ONE)]["debt_line"] == {
        "tp": 1, "fp": 5, "fn": 1, "precision": "0.167", "recall": "0.500", "f1": "0.250"}
    assert (vision["companies"], vision["score"]) == (1, "0.667")
    assert vision["text_on_the_same_companies"]["score"] == "1.000"
    assert world.step("report") == 0


def test_a_check_that_stops_on_a_good_reply_counts_0(scored):
    path = scored.out / "text-T1" / "extraction_run.jsonl"
    path.write_text(path.read_text().replace('"ok"', '"failed"', 1))
    found = Benchmark(scored.out).build()["text-T1/scores.json"]
    assert (found["check_stopped"], found["score"]) == ([ONE], "0.500")


# --- check_winner and check_cost -----------------------------------------------------------------


def test_check_winner(scored, capsys):
    arguments = [str(scored.out)]
    assert check_winner(arguments) == 0
    assert "winner T1" in capsys.readouterr().out
    winner = scored.read("winner.json")
    assert [one["name"] for one in winner["ranking"]] == ["T1", "T2", "T3"] and winner["vision"] == ["T1", "T2"]
    for name, old, new in (("winner.json", '"T1"', '"T2"'), ("text-T2/scores.json", "0.722", "0.822"),
                           ("text-T2/covenant.jsonl", '"<"', '"<="')):
        path = scored.out / name
        text = path.read_text()
        path.write_text(text.replace(old, new, 1))
        assert text != path.read_text() and check_winner(arguments) == 1
        path.write_text(text)
    (scored.out / "text-T3" / "scores.json").unlink()
    assert check_winner(arguments) == 1
    assert "text-T3/scores.json: no such file" in capsys.readouterr().err


def test_check_cost(scored, capsys):
    arguments = [str(scored.out), "--cap"]
    assert check_cost([*arguments, "0.07"]) == 0  # 7 calls of US$ 0.01
    assert check_cost([*arguments, "0.069"]) == 1
    (scored.out / "ledger.json.lock").touch()
    assert check_cost([*arguments, "8"]) == 1
    assert "lock is there" in capsys.readouterr().err
    (scored.out / "ledger.json.lock").unlink()
    ledger = scored.read("ledger.json")
    for change in ({"total_usd": "0.06"}, {"calls": ledger["calls"][1:], "total_usd": "0.06"},
                   {"reservations": {"x": {"worst_usd": "7.94"}}}):
        (scored.out / "ledger.json").write_text(json.dumps({**ledger, **change}))
        assert check_cost([*arguments, "8"]) == 1
    (scored.out / "ledger.json").write_text(json.dumps(ledger))
    next((scored.out / "text-T3" / "runs" / "previous").iterdir()).unlink()
    assert check_cost([*arguments, "8"]) == 1
    assert "in the ledger and in no saved run" in capsys.readouterr().err


# --- the runner ----------------------------------------------------------------------------------


def test_the_order_of_work_and_the_second_attempts(scored, capsys):
    both = [ONE, TWO]
    assert scored.asked == [("text-T1", both), ("text-T2", both), ("text-T3", both), ("text-T3", [TWO])]
    assert scored.waits == []
    assert not (scored.out / "ledger.json.lock").exists()
    assert scored.step("text") == scored.step("retry") == 0 and len(scored.asked) == 4  # nothing left to ask
    capsys.readouterr()
    assert scored.step("report") == 0
    shown = capsys.readouterr().out
    assert "**Winner: T1** (`invented/one`)" in shown and "| T2 | `invented/two` | 0.722 |" in shown


def test_a_step_out_of_order_is_refused(world, capsys):
    assert world.step("text") == 1  # no price list
    world.step("prices")
    assert world.step("text", "--only", "T2") == 1
    assert "these come first: text-T1" in capsys.readouterr().err
    assert world.step("retry") == world.step("score") == world.step("vision") == 1
    assert world.asked == []
    assert world.step("text", "--only", "T1") == world.step("text", "--only", "T2") == 0
    assert world.step("text", "--only", "T9") == 1
    assert world.step("score") == 1
    assert world.step("score", "--unfinished") == 0
    winner = world.read("winner.json")
    assert winner["not_finished"] == {"T3": {"model": "invented/three", "reason": "2 of 2 companies have no end yet"}}
    assert not (world.out / "text-T3").exists()


def test_a_paid_step_needs_a_clean_and_unchanged_repository(world, capsys):
    assert world.step("prices", commit=False) == 0
    assert world.step("text", commit=False) == 1
    assert "not committed: store/benchmark/prices.json" in capsys.readouterr().err
    world.commit()
    gold = world.root / "store" / "gold" / "settled" / "set_aside.json"
    gold.write_text(gold.read_text() + "\n")
    assert world.step("text", commit=False) == 1
    assert "not committed: store/gold/settled/set_aside.json" in capsys.readouterr().err
    git(world.root, "checkout", "-q", "--", "store/gold")
    (world.root / "src" / "warehouse" / "b.py").write_text("# changed\n")
    world.commit()
    assert world.step("text", commit=False) == 1
    assert "src/warehouse is git tree" in capsys.readouterr().err
    assert world.asked == []


def test_a_gold_that_fails_its_check_stops_a_paid_step(world, monkeypatch, capsys):
    world.step("prices")
    monkeypatch.setattr(runner.check_gold, "main", lambda arguments: 1)
    assert world.step("text") == 1 and world.asked == []
    assert "check_gold does not pass" in capsys.readouterr().err


def test_a_call_that_was_not_billed_is_tried_again_after_a_wait(world):
    world.step("prices")
    world.events["text-T1", TWO] = [LIMIT, LIMIT, TIMEOUT]
    world.events["text-T2", TWO] = [LIMIT] * 9
    assert world.step("text") == 0
    assert world.asked[:3] == [("text-T1", [ONE, TWO]), ("text-T1", [TWO]), ("text-T1", [TWO])]
    assert [name for name, _ in world.asked].count("text-T2") == 6
    assert world.waits == [60] * 7
    assert world.step("retry") == 0
    assert world.asked[-1] == ("text-T1", [TWO])
    assert world.step("score") == 0
    assert world.read("text-T1/scores.json")["score"] == "1.000"
    assert world.read("text-T2/scores.json")["by_company"][str(TWO)]["status"] == "failed"


def test_the_step_stops_when_no_company_gets_an_answer(world, capsys):
    world.step("prices")
    world.events = {("text-T1", ONE): [LIMIT], ("text-T1", TWO): [LIMIT]}
    assert world.step("text") == 1 and len(world.asked) == 1
    assert "no call of 2 companies was accepted" in capsys.readouterr().err
    assert world.step("text") == 0 and world.waits == [60]


def test_another_model_name_stops_the_configuration_only(world):
    world.step("prices")
    world.events["text-T1", ONE] = ["other model"]
    assert world.step("text") == world.step("retry") == world.step("score") == 0
    assert world.asked == [("text-T1", [ONE, TWO]), ("text-T2", [ONE, TWO]), ("text-T3", [ONE, TWO])]
    assert not (world.out / "text-T1" / "runs" / f"{TWO}.json").exists()
    winner = world.read("winner.json")
    assert (winner["winner"], winner["not_finished"]["T1"]["reason"]) == (
        "T2", "a reply names another model: invented/changed")
    assert not (world.out / "text-T1" / "scores.json").exists()


def test_a_refusal_is_final_and_a_killed_run_keeps_its_first_reply(world):
    world.step("prices")
    world.events = {("text-T1", ONE): ["refused"], ("text-T2", ONE): ["killed"]}
    assert world.step("text") == world.step("retry") == world.step("score") == 0
    assert len(world.asked) == 3
    assert world.read("text-T1/scores.json")["failures"]["refusals"] == 1
    assert world.read("text-T1/scores.json")["score"] == "0.500"
    assert world.read("text-T2/scores.json")["score"] == "1.000"


def test_the_cap_and_other_stops_of_the_command_stop_the_step(world, capsys):
    world.step("prices")
    world.exit = 3
    assert world.step("text") == 1 and len(world.asked) == 1
    assert "exit code 3" in capsys.readouterr().err


def changed_prices(monkeypatch, change):
    data = json.loads((FIXTURES / "prices.json").read_text())
    change(data["data"])
    monkeypatch.setattr(runner.Prices, "fetch", lambda **_: Prices(data))


def test_1_model_out_and_the_others_run(world, monkeypatch):
    changed_prices(monkeypatch, lambda models: models[0]["architecture"].update(input_modalities=["text"]))
    assert [world.step(step) for step in ("prices", "text", "retry", "score")] == [0] * 4
    assert [name for name, _ in world.asked] == ["text-T2", "text-T3"]
    assert "does not read an image" in world.read("winner.json")["not_finished"]["T1"]["reason"]


@pytest.mark.parametrize("change, words", [
    (lambda models: models.__delitem__(slice(2)), "2 models are out"),
    (lambda models: models[2]["pricing"].update(completion="0.01"), "above the cap"),
])
def test_prices_that_stop_the_benchmark_leave_no_file(world, monkeypatch, capsys, change, words):
    changed_prices(monkeypatch, change)
    assert world.step("prices") == 1
    assert words in capsys.readouterr().err
    assert not (world.out / "prices.json").exists()


def test_a_dry_run_asks_and_writes_nothing(world, monkeypatch, capsys):
    monkeypatch.setattr(runner.Prices, "fetch", lambda **_: pytest.fail("a request"))
    for step in ("prices", "text", "retry"):
        assert world.step(step, "--dry-run", "--prices", str(FIXTURES / "prices.json")) == 0
    shown = capsys.readouterr().out
    assert "text-T1: 2 companies, worst case US$ 0.0" in shown and f": {ONE} {TWO}\n" in shown
    assert world.asked == [] and not world.out.exists()
    assert world.step("text", "--dry-run") == 1


def test_the_text_runs_and_the_prices_are_closed_after_later_steps(scored, capsys):
    assert scored.step("prices") == 1
    assert scored.step("vision") == 1
    assert "page images are missing" in capsys.readouterr().err
    (scored.out / "vision-T1" / "runs").mkdir(parents=True)
    (scored.out / "vision-T1" / "runs" / f"{ONE}.json").write_text(json.dumps(saved("ok")))
    scored.commit()
    assert scored.step("text") == 1
    assert "the text runs are closed" in capsys.readouterr().err


# --- a second round beside the first -------------------------------------------------------------


def test_a_round_with_no_vision_and_2_groups_of_companies(second, capsys):
    second.facts["text-T2", ONE, "debt_line"] = []
    assert second.step("prices") == 0
    shown = capsys.readouterr().out
    assert "worst case of all text runs: US$" in shown and "of vision" not in shown
    assert [second.step(step) for step in ("text", "retry", "score")] == [0] * 3
    assert second.read("winner.json")["vision"] == []
    assert check_winner([str(second.out)]) == check_cost([str(second.out), "--cap", "8"]) == 0
    capsys.readouterr()
    for step in ("vision", "vision-retry"):
        assert second.step(step) == 1
        assert "docs/BENCHMARK_ROUND1B.md says that this round has no vision runs" in capsys.readouterr().err
    assert second.step("report") == 0
    shown = capsys.readouterr().out
    assert "vision" not in shown.lower()
    # Company ONE has no debt line of T2: 0, 1 and 1 in the 3 tables. Company TWO is right in all of them.
    assert "| text-T2 | development (1) | 0.667 | 0.000 / 0.000 / 0.000 |" in shown
    assert "| text-T2 | others (1) | 1.000 | 1.000 / 1.000 / 1.000 |" in shown


def test_a_rule_without_development_companies_has_no_table_of_them(scored, capsys):
    capsys.readouterr()
    assert scored.step("report") == 0
    assert "development" not in capsys.readouterr().out


def test_the_preflight_uses_the_rule_of_its_round(second, capsys):
    """Round 1 has the old trees in its rule, so it refuses. Round 1b names the new ones, so it starts."""
    rule = (second.root / RULES["store/benchmark_1b"]).read_text()
    (second.root / RULES["store/benchmark"]).write_text(rule.replace("git tree `", "git tree `0000000"))
    second.commit()
    first, fresh = second.root / "store" / "benchmark", second.out
    second.out = first
    assert second.step("prices") == 1
    assert "src/extraction_v2 is git tree" in capsys.readouterr().err
    second.out = fresh
    assert second.step("prices") == second.step("text") == 0
    assert not (first / "prices.json").exists()


@pytest.mark.parametrize("change", [
    lambda rule: rule.replace(NO_VISION, ""),  # no word about vision
    lambda rule: rule.replace(NO_VISION, f"{NO_VISION}\n\n{VISION_ROW}"),  # both
    lambda rule: rule.replace(f"companies | {ONE} |", "companies | the first one |"),
    lambda rule: rule.replace(f"companies | {ONE} |", "companies | 5 |"),  # not in the gold
])
def test_an_unclear_rule_is_refused(second, change):
    assert second.step("prices") == 0
    path = second.root / RULES["store/benchmark_1b"]
    text = path.read_text()
    assert change(text) != text
    path.write_text(change(text))
    with pytest.raises(ScoreError):
        Benchmark(second.out)


def test_the_real_command_with_a_mocked_endpoint(world, monkeypatch):
    """The arguments fit src.extraction_v2, and its files can be scored and counted."""
    monkeypatch.setenv("OPENROUTER_API_KEY", "invented-key")
    listed = (FIXTURES / "prices.json").read_bytes()

    def endpoint(request):
        if request.method == "GET":
            return httpx2.Response(200, content=listed)
        body = json.loads(request.content)
        assert (body["reasoning"], body["max_tokens"]) == ({"effort": "low"}, 64_000)
        name = "retry" if "=== items of your last answer" in body["messages"][1]["content"] else "first"
        return make.completion((make.HERE / "mock" / f"{name}.json").read_text(), model=body["model"])

    client = httpx2.Client(transport=httpx2.MockTransport(endpoint))
    world.extract = lambda arguments, must_stop: cli.main(arguments, http_client=client)
    assert [world.step(step) for step in ("prices", "text", "retry", "score")] == [0] * 4
    assert check_winner([str(world.out)]) == 0
    assert check_cost([str(world.out), "--cap", "0.06"]) == 0  # 3 models, 2 calls each for company ONE
    found = world.read("text-T1/scores.json")
    # The invented replies hold 4 debt lines, and none of them is in this gold.
    assert found["by_company"][str(ONE)]["debt_line"] == {"tp": 0, "fp": 4, "fn": 3}
    assert found["by_company"][str(TWO)]["status"] == "done"


def test_the_child_gets_a_placeholder_for_the_key(monkeypatch):
    monkeypatch.delenv("OPENROUTER_API_KEY", raising=False)
    seen = {}

    class Process:
        def __init__(self, arguments, cwd, env):
            seen.update(arguments=arguments, key=env["OPENROUTER_API_KEY"], signals=[])
            self.looks = 0

        def wait(self, timeout):
            self.looks += 1
            if self.looks < 4:
                raise subprocess.TimeoutExpired("x", timeout)
            return 3

        def send_signal(self, number):
            seen["signals"].append(number)

    monkeypatch.setattr(runner.subprocess, "Popen", Process)
    assert runner.start(["--out", "x"], lambda: True) == 3
    assert seen["arguments"][1:] == ["-m", "src.extraction_v2", "--out", "x"]
    assert (seen["key"], seen["signals"]) == ("proxy-injected", [runner.signal.SIGINT])
    assert "OPENROUTER_API_KEY" not in os.environ
