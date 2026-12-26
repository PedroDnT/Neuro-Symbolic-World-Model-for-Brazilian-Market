"""The scores of the benchmark: sections 4 to 6 of the rule of its round, and the states of section 7.

The rule file is docs/BENCHMARK_ROUND1.md for store/benchmark. check_order.RULES has the one of each other round.

A configuration is 1 output directory of src/extraction_v2, store/benchmark/text-T1 for example. build() reads these
directories, the settled gold and the Rule section, and gives the content of every scores.json and of winner.json.
It writes nothing and calls nothing. The same input always gives the same result, so check_winner.py can compare.

Amounts are Decimal and averages are Fraction. A number is rounded only when it is written down.
"""
from __future__ import annotations

import hashlib
import json
import re
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Iterable, Optional

from src.benchmark.check_gold import PAIRED
from src.benchmark.check_order import RULES, RUNS_DIR, rule_section, runs_dir
from src.extraction.validate import normalize
from src.extraction_v2.check import LISTS
from src.extraction_v2.cost import Prices
from src.extraction_v2.schemas import UNIT_FACTORS, parse_level, parse_number
from src.extraction_v2.writer import FINAL, RUNS, SETTINGS, cost, read_json, replies
from src.warehouse.periods import calendar_years

MINIMUM = Decimal("0.800")  # the lowest score of a winner
MEASURES = ("precision", "recall", "f1")
UNBILLED_TRIES = 5  # after the first call that was not billed
PRICES, SCORES, WINNER = "prices.json", "scores.json", "winner.json"
OPEN = ("new", "retry", "cut")  # outcomes of a company that has no end yet
# What must be equal, and the amount of a bucket, which has a tolerance. 0 in the other tables.
Key = tuple[tuple, Decimal]


class ScoreError(ValueError):
    """The rule, the gold or a run directory cannot be used."""


# --- the rule ------------------------------------------------------------------------------------


@dataclass(frozen=True)
class Rule:
    models: dict[str, str]  # T1 -> model id
    vision: list[int]  # the companies of the vision runs. Empty when the rule says that there are none
    trees: dict[str, str]  # path -> the start of its git tree
    instructions: str
    check_version: str
    development: list[int]  # the companies whose errors were read to write the instructions. Can be empty


def read_rule(root: Path, runs: str = RUNS_DIR) -> Rule:
    """The rule of a round. 2 rows of its tables are optional:

    | Vision runs | none |                      the round has no vision runs, and no table of vision companies
    | Development companies | 1234, 5678 |      CVM codes. The report then shows them apart from the others
    """
    text = rule_section((root / RULES[runs]).read_text(encoding="utf-8")) or ""
    instructions = re.search(r"^\| Instructions \| `([^`]+)`", text, re.M)
    version = re.search(r"with check version (\w+)", text)
    no_vision = re.search(r"^\| Vision runs \| none \|", text, re.M)
    row = re.search(r"^\| Development companies \|(.*)", text, re.M)
    codes = re.fullmatch(r" (\d+(?:, \d+)*) \|\s*", row[1]) if row else None
    rule = Rule(
        models=dict(re.findall(r"^\| (T\d+) \| `([^`]+)` \|", text, re.M)),
        vision=[int(code) for code in re.findall(r"^\| [^|]+\((\d+)\) \| \d+ \|", text, re.M)],
        trees=dict(re.findall(r"`([^`]+)` is git tree `([0-9a-f]{7,40})`", text)),
        instructions=instructions[1] if instructions else "", check_version=version[1] if version else "",
        development=[int(code) for code in codes[1].split(", ")] if codes else [])
    if (not all((rule.models, rule.trees, rule.instructions, rule.check_version))
            or bool(rule.vision) == bool(no_vision) or bool(row) != bool(codes)):
        raise ScoreError(f"the Rule section of {RULES[runs]} cannot be read: {rule}")
    return rule


# --- pairs ---------------------------------------------------------------------------------------


def make_keys(table: str, items: Iterable[dict]) -> list[Key]:
    """The compared fields of each item. The same covenant counts once in a company."""
    keys = []
    for item in items:
        values = [Decimal(item[name]) if name in ("amount_brl", "threshold") and item[name] is not None else item[name]
                  for name in PAIRED[table]]
        keys.append((tuple(values[:-1]), values[-1]) if table == "maturity_bucket" else (tuple(values), Decimal(0)))
    return list(dict.fromkeys(keys)) if table == "covenant" else keys


def near(amount: Decimal, gold: Decimal) -> bool:
    return abs(amount - gold) * 100 <= gold


def pair(gold: list[Key], records: list[Key]) -> tuple[int, list[Key], list[Key]]:
    """(number of pairs, gold items left, records left). From the smallest gold amount to the largest, each item takes
    the smallest free record within 1 %. Where nothing has a tolerance, this counts equal keys."""
    free: dict[tuple, list[Decimal]] = defaultdict(list)
    for same, amount in sorted(records, key=lambda key: key[1]):
        free[same].append(amount)
    missing = []
    for same, amount in sorted(gold, key=lambda key: key[1]):
        taken = next((one for one in free[same] if near(one, amount)), None)
        if taken is None:
            missing.append((same, amount))
        else:
            free[same].remove(taken)
    return len(gold) - len(missing), missing, [(same, amount) for same, left in free.items() for amount in left]


@dataclass
class Part:
    """1 table of 1 company."""

    pairs: int
    missing: list[Key]
    wrong: list[Key]
    failed: bool = False

    @property
    def counts(self) -> tuple[int, int, int]:
        return self.pairs, len(self.wrong), len(self.missing)


def compare(gold: list[Key], aside: list[Key], records: list[Key]) -> Part:
    pairs, missing, left = pair(gold, records)
    return Part(pairs, missing, pair(aside, left)[2])


def rates(tp: int, fp: int, fn: int, failed: bool = False) -> dict[str, Fraction]:
    if failed or not tp:
        # No gold item and no wrong record: to give nothing is the right answer.
        return dict.fromkeys(MEASURES, Fraction(int(not failed and not fp and not fn)))
    return dict(zip(MEASURES, (Fraction(tp, tp + fp), Fraction(tp, tp + fn), Fraction(2 * tp, 2 * tp + fp + fn))))


def mean(values: Iterable[Fraction]) -> Optional[Fraction]:
    values = list(values)
    return sum(values, Fraction(0)) / len(values) if values else None


def rounded(value: Optional[Fraction]) -> Optional[str]:
    """3 decimals, and half goes up. No value here is negative."""
    if value is None:
        return None
    whole = (value * 2000 + 1) // 2
    return f"{whole // 1000}.{whole % 1000:03d}"


# --- the gold ------------------------------------------------------------------------------------


class Gold:
    def __init__(self, directory: Path) -> None:
        settled = directory / "settled"
        self.files = sorted([*settled.glob("[0-9]*.json"), settled / "set_aside.json", settled / "picture_facts.json"])
        self.companies = {int(path.stem): read_json(path) for path in settled.glob("[0-9]*.json")}
        if not self.companies:
            raise ScoreError(f"no settled gold in {settled}")
        self._aside, self._pictures = read_json(settled / "set_aside.json"), read_json(settled / "picture_facts.json")

    def items(self, cd_cvm: int, table: str) -> list[Key]:
        return make_keys(table, (one["pairing"] for one in self.companies[cd_cvm][LISTS[table]]))

    def _apart(self, entries: list[dict], cd_cvm: int, table: str) -> list[Key]:
        return make_keys(table, (one["pairing"] for one in entries if (one["cd_cvm"], one["table"]) == (cd_cvm, table)))

    def unclear(self, cd_cvm: int, table: str) -> list[Key]:
        return self._apart(self._aside, cd_cvm, table)

    def pictures(self, cd_cvm: int, table: str) -> list[Key]:
        return self._apart(self._pictures, cd_cvm, table)

    def aside(self, cd_cvm: int, table: str) -> list[Key]:
        """Everything that gives no point and costs no point."""
        return self._apart(self._aside + self._pictures, cd_cvm, table)

    def circulante(self, cd_cvm: int) -> dict[str, dict]:
        """Basis -> the fields of the gold bucket "Circulante"."""
        found: dict[str, dict] = {}
        for one in self.companies[cd_cvm]["maturity_buckets"]:
            if normalize(one["item"]["period_label"]) == "circulante":
                found.setdefault(one["pairing"]["amount_basis"], one["pairing"])
        return found


# --- a run directory -----------------------------------------------------------------------------


def kind(run: dict) -> str:
    """What 1 run of 1 company is: done, refused, failed (an attempt), unbilled (not an attempt), or cut: the first
    reply is good, and the process was killed before the run got its status."""
    if run["status"] in FINAL:
        return "refused" if run["status"] == "refused" else "done"
    good = [call for call in run["calls"] if call["error"] is None]
    if any(call["value"] is None for call in good):
        return "refused"
    if any(call["method"] == "extract" for call in good):
        return "cut"
    paid = any(call["error"] is not None and call["cost_basis"] != "not_billed" for call in run["calls"])
    return "failed" if paid else "unbilled"


def outcome(attempts: list[dict]) -> str:
    """done, refused, failed or no_host are ends. new needs a first attempt, retry a second one, and cut a repair."""
    if not attempts:
        return "new"
    kinds = [kind(run) for run in attempts]
    if kinds[-1] in ("done", "refused", "cut"):
        return kinds[-1]
    if kinds.count("failed") > 1:
        return "failed"
    if kinds.count("unbilled") > UNBILLED_TRIES:
        return "no_host" if "HTTP 404" in (attempts[-1]["error"] or "") else "failed"
    return "retry" if "failed" in kinds else "new"


def _lines(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").split("\n") if line]


@dataclass
class Run:
    """1 configuration, as it is on the disk. `names` are the model names that a reply may report."""

    directory: Path
    model: str
    names: set[str]
    companies: list[int]
    attempts: dict[int, list[dict]] = field(init=False)

    def __post_init__(self) -> None:
        self.attempts = defaultdict(list)
        earlier = [read_json(path) for path in (self.directory / RUNS / "previous").glob("*.json")]
        latest = [read_json(path) for path in (self.directory / RUNS).glob("*.json")]
        for run in sorted(earlier, key=lambda run: run["started_at"]) + latest:
            self.attempts[run["cd_cvm"]].append(run)
        if self.directory.is_dir() and (self.directory / SETTINGS).exists():
            if (model := read_json(self.directory / SETTINGS)["model"]) != self.model:
                raise ScoreError(f"{self.directory} holds runs of {model}, not of {self.model}")

    @property
    def calls(self) -> list[dict]:
        return [call for runs in self.attempts.values() for run in runs for call in run["calls"]]

    def outcome(self, cd_cvm: int) -> str:
        return outcome(self.attempts.get(cd_cvm, []))

    def stopped(self) -> Optional[str]:
        """Why this configuration can never finish."""
        if wrong := sorted({call["model_reported"] for call in self.calls} - self.names - {None}):
            return f"a reply names another model: {', '.join(wrong)}"
        if any(self.outcome(code) == "no_host" for code in self.companies):
            return "no host serves the model at the list price"
        return None

    def open(self) -> list[int]:
        return [] if self.stopped() else [code for code in self.companies if self.outcome(code) in OPEN]

    def unfinished(self) -> Optional[str]:
        """Why this configuration is not finished. None for a finished one."""
        left = len(self.open())
        return self.stopped() or (f"{left} of {len(self.companies)} companies have no end yet" if left else None)

    def cost(self) -> Decimal:
        return sum((cost(run) for runs in self.attempts.values() for run in runs), Decimal(0))


@dataclass
class Records:
    """The output files of the check, and the state of each company."""

    run: Run
    status: dict[int, str] = field(init=False)

    def __post_init__(self) -> None:
        directory = self.run.directory
        listed = {one["cd_cvm"]: one for one in _lines(directory / "extraction_run.jsonl")}
        latest = {code: runs[-1]["run_id"] for code, runs in self.run.attempts.items() if runs}
        if {code: one["run_id"] for code, one in listed.items()} != latest:
            raise ScoreError(f"the output files of {directory} are older than its replies: run --recheck")
        # A good reply on which the check stopped has the status failed only in the output files.
        self.status = {code: self.run.outcome(code) for code in listed}
        self.status |= {code: "failed" for code, one in listed.items()
                        if one["status"] == "failed" and self.status[code] == "done"}
        self.dates = {one["cd_cvm"]: date.fromisoformat(one["reference_date"])
                      for one in _lines(directory / "document.jsonl")}
        self.facts: dict[tuple[int, str], list[dict]] = defaultdict(list)
        for table in LISTS:
            for one in _lines(directory / f"{table}.jsonl"):
                self.facts[one["cd_cvm"], table].append(one)
        self.dropped = read_json(directory / "dropped.json")

    def keys(self, cd_cvm: int, table: str) -> list[Key]:
        return make_keys(table, self.facts[cd_cvm, table])

    def first_reply(self, cd_cvm: int, table: str, circulante: dict[str, dict]) -> tuple[list[Key], int]:
        """The items of the first reply, before the check, and the number of items that have no values."""
        runs = self.run.attempts.get(cd_cvm) or [{"calls": []}]
        answers = replies(runs[-1])[:1]
        items = [item.model_dump() for answer in answers for item in getattr(answer, LISTS[table])]
        values = [_values(table, item, self.dates[cd_cvm], circulante) for item in items]
        good = [one for one in values if one is not None]
        return make_keys(table, good), len(values) - len(good)


def _values(table: str, item: dict, reference: date, circulante: dict[str, dict]) -> Optional[dict]:
    """The compared fields of an item as the model wrote it. None when a number or its unit cannot be used."""
    try:
        if table == "covenant":
            factor = UNIT_FACTORS[item["unit"]] if item["level_unit"] == "reais" else 1
            return {**item, "threshold": parse_level(item["threshold"]) * factor}
        if not item["amounts"]:
            return {**item, "amount_brl": None} if table == "debt_line" else None
        amount = sum(map(parse_number, item["amounts"]), Decimal(0)) * UNIT_FACTORS[item["unit"]]
        if table == "debt_line":
            return {**item, "amount_brl": amount}
        item = {**item, "amount_brl": abs(amount) if item["printed_as_outflow"] else amount}
        if normalize(item["period_label"]) == "circulante" and item["amount_basis"] in circulante:
            return {**circulante[item["amount_basis"]], "amount_brl": item["amount_brl"]}
        if item["period_basis"] == "relative":
            first, last = calendar_years(reference, item["from_months"], item["to_months"])
            return {**item, "first_year": first, "last_year": last}
        last = None if item["last_year"] is None else int(item["last_year"])
        first = int(item["first_year"]) + item["starts_after_first_year"]
        return {**item, "first_year": first, "last_year": last, "from_months": None, "to_months": None}
    except (KeyError, TypeError, ValueError):
        return None


# --- the measures --------------------------------------------------------------------------------


Parts = dict[tuple[int, str], Part]


def _parts(records: Records, gold: Gold, companies: list[int]) -> Parts:
    parts = {}
    for code in companies:
        for table in LISTS:
            if records.status.get(code) == "done":
                part = compare(gold.items(code, table), gold.aside(code, table), records.keys(code, table))
            else:
                part = Part(0, gold.items(code, table), [], failed=True)
            parts[code, table] = part
    return parts


def _tables(parts: Parts, companies: list[int]) -> dict[str, dict[str, Fraction]]:
    """The plain averages over the companies."""
    found = {(code, table): rates(*part.counts, failed=part.failed) for (code, table), part in parts.items()}
    return {table: {name: mean(found[code, table][name] for code in companies) for name in MEASURES} for table in LISTS}


def _score(tables: dict[str, dict[str, Fraction]]) -> dict:
    return {"score": rounded(mean(tables[table]["f1"] for table in LISTS)),
            "tables": {table: {name: rounded(value) for name, value in one.items()} for table, one in tables.items()}}


def _before_check(records: Records, gold: Gold, companies: list[int], table: str) -> dict:
    pairs = items = 0
    for code in companies:
        keys, bad = records.first_reply(code, table, gold.circulante(code))
        part = compare(gold.items(code, table), gold.aside(code, table), keys)
        pairs, items = pairs + part.pairs, items + part.pairs + len(part.wrong) + bad
    return {"pairs": pairs, "items": items, "precision": rounded(Fraction(pairs, items)) if items else None}


def _wrong(parts: Parts, gold: Gold, table: str) -> dict:
    """Wrong debt lines or buckets, by the kind of error. A null is no number, so it is never from another column."""
    column = other = 0
    for (code, name), part in parts.items():
        if name != table or part.failed:
            continue
        known = gold.items(code, table) + gold.aside(code, table)
        for same, amount in part.wrong:
            if table == "debt_line":
                there = same[0] is None or any(one[0] == same[0] for one, _ in known)
            else:
                there = any(near(amount, one) for _, one in known)
            column, other = column + (not there), other + there
    return {"wrong_column": column, "wrong_field": other}


def _strict_sign(parts: Parts) -> int:
    """Wrong covenants that would be pairs without the difference between < and <=, and between > and >=."""
    def relaxed(keys: list[Key]) -> list[Key]:
        return [((metric, sign.rstrip("="), *rest), amount) for (metric, sign, *rest), amount in keys]

    return sum(pair(relaxed(part.missing), relaxed(part.wrong))[0]
               for (_, table), part in parts.items() if table == "covenant")


def _coverage(records: Records, gold: Gold, parts: Parts, companies: list[int]) -> dict:
    """The debt lines of the model against those of the gold. null when the gold has no amount."""
    shares, another = {}, []
    for code in companies:
        ours, theirs = (sum((same[0] or Decimal(0) for same, _ in keys), Decimal(0))
                        for keys in (records.keys(code, "debt_line"), gold.items(code, "debt_line")))
        share = Fraction(ours) / Fraction(theirs) if theirs else None
        shares[str(code)] = rounded(share)
        low = rates(*parts[code, "debt_line"].counts, failed=parts[code, "debt_line"].failed)["f1"] < Fraction(1, 2)
        if share is not None and low and Fraction(95, 100) <= share <= Fraction(105, 100):
            another.append(code)
    return {"by_company": shares, "probably_another_table": another}


def operations(run: Run) -> dict:
    """Cost, failures and hosts. They exist also for a configuration that is not finished."""
    every = [one for runs in run.attempts.values() for one in runs]
    kinds = Counter(kind(one) for one in every)
    hosts = Counter((call["provider"] or "not named", call["model_reported"] or "not named")
                    for call in run.calls if call["error"] is None)
    return {
        "cost_usd": format(run.cost(), "f"),
        "failures": {
            "failed_attempts": kinds["failed"], "calls_not_billed": kinds["unbilled"], "refusals": kinds["refused"],
            "cut_replies": sum((call["error"] or "").startswith("IncompleteReply") for call in run.calls),
            "failed_second_calls": sum(
                one["retry_error"] is not None and [call["method"] for call in one["calls"]].count("extract") > 1
                for one in every)},
        "hosts": [{"host": host, "model": model, "replies": count} for (host, model), count in sorted(hosts.items())],
    }


def _pictures(records: Records, gold: Gold, companies: list[int]) -> dict:
    """The first reply against the picture facts, for each company that has some: "CPFL with vision"."""
    found: dict[str, dict] = {}
    for code in companies:
        for table in LISTS:
            if facts := gold.pictures(code, table):
                keys, bad = records.first_reply(code, table, gold.circulante(code))
                tp, fp, fn = compare(facts, gold.unclear(code, table), keys).counts
                found.setdefault(str(code), {})[table] = {
                    "tp": tp, "fp": fp + bad, "fn": fn,
                    **{name: rounded(value) for name, value in rates(tp, fp + bad, fn).items()}}
    return found


def score(run: Run, gold: Gold, companies: list[int]) -> dict:
    """The content of scores.json for these companies."""
    records = Records(run)
    parts = _parts(records, gold, companies)
    status = {code: records.status[code] for code in companies}
    totals = {table: [sum(parts[code, table].counts[at] for code in companies) for at in range(3)] for table in LISTS}
    filled = {table: [code for code in companies if gold.items(code, table)] for table in LISTS}
    return {
        "configuration": run.directory.name, "model": run.model, "companies": len(companies),
        **_score(_tables(parts, companies)),
        **operations(run),
        "check_stopped": [code for code in companies if status[code] == "failed" and run.outcome(code) == "done"],
        "all_items": {table: {**dict(zip(("tp", "fp", "fn"), counts)),
                              **{name: rounded(value) for name, value in rates(*counts).items()}}
                      for table, counts in totals.items()},
        "without_empty_companies": {
            table: {"companies": len(codes),
                    "f1": rounded(mean(rates(*parts[code, table].counts, failed=parts[code, table].failed)["f1"]
                                       for code in codes))} for table, codes in filled.items()},
        "before_check": {table: _before_check(records, gold, companies, table) for table in LISTS},
        "dropped": dict(sorted(Counter(one["reason"] for one in records.dropped if one["cd_cvm"] in status).items())),
        "wrong_records": {table: _wrong(parts, gold, table) for table in ("debt_line", "maturity_bucket")},
        "strict_sign": _strict_sign(parts),
        "debt_coverage": _coverage(records, gold, parts, companies),
        "by_company": {str(code): {
            "status": status[code],
            **{table: dict(zip(("tp", "fp", "fn"), parts[code, table].counts)) for table in LISTS},
        } for code in companies},
    }


# --- the winner ----------------------------------------------------------------------------------


def rank(scores: dict[str, dict]) -> list[str]:
    """T names, best first: the score, the covenant F1, the lower cost, the lower number."""
    return sorted(scores, key=lambda name: (
        -Decimal(scores[name]["score"]), -Decimal(scores[name]["tables"]["covenant"]["f1"]),
        Decimal(scores[name]["cost_usd"]), int(name[1:])))


def choose(scores: dict[str, dict]) -> dict:
    """The winner among the finished text configurations, and the best 2 for the vision runs."""
    order = rank(scores)
    best = scores[order[0]]["score"] if order else None
    winner = None
    if len(order) < 2:
        reason = f"no winner: {len(order)} finished text configurations, and the rule needs 2. The owner decides"
    elif Decimal(best) < MINIMUM:
        reason = f"no winner: the best score is {best}, below {MINIMUM}. The owner decides"
    else:
        winner, reason = order[0], f"the highest score by the rule, {best}, and at least {MINIMUM}"
    return {
        "winner": winner, "model": scores[winner]["model"] if winner else None, "reason": reason,
        "ranking": [{"name": name, "model": scores[name]["model"], "score": scores[name]["score"],
                     "covenant_f1": scores[name]["tables"]["covenant"]["f1"], "cost_usd": scores[name]["cost_usd"]}
                    for name in order],
        "vision": order[:2] if len(order) > 1 else [],
    }


class Benchmark:
    """The runs directory of a round, with the rule and the gold of the same repository."""

    def __init__(self, directory: Path, prices: Optional[Prices] = None) -> None:
        self.directory = directory.resolve()
        self.root = self.directory.parents[1]
        self.rule = read_rule(self.root, runs_dir(self.directory))
        self.gold = Gold(self.directory.parent / "gold")
        if unknown := set(self.rule.development) - self.gold.companies.keys():
            raise ScoreError(f"development companies with no gold: {sorted(unknown)}")
        self.prices = prices or Prices.load(self.directory / PRICES)
        self.out = models_out(self.rule, self.prices)

    def run(self, name: str, reader: str = "text") -> Run:
        """The state on the disk of 1 configuration, also when nothing was run yet."""
        model = self.rule.models[name]
        slug = None if name in self.out else self.prices.entry(model).get("canonical_slug")
        companies = self.rule.vision if reader == "vision" else sorted(self.gold.companies)
        return Run(self.directory / f"{reader}-{name}", model, {model, slug or model}, companies)

    def build(self, vision: bool = True) -> dict[str, dict]:
        """File name -> content, for each scores.json and winner.json. The vision runs do not change winner.json."""
        files, scores, missing, inputs = {}, {}, {}, {}
        for name, model in self.rule.models.items():
            run = self.run(name)
            if reason := self.out.get(name) or run.unfinished():
                missing[name] = {"model": model, "reason": reason}
                continue
            scores[name] = files[f"text-{name}/{SCORES}"] = score(run, self.gold, run.companies)
            inputs[f"text-{name}"] = self._hashes(run.directory.rglob("*.json*"), run.directory)
        chosen = choose(scores)
        if not self.rule.vision:
            chosen["vision"] = []
        for name in chosen["vision"] if vision else ():
            run = self.run(name, "vision")
            # When the run is not finished, the companies that have an end are reported.
            if done := [code for code in run.companies if run.outcome(code) not in (*OPEN, "no_host")]:
                files[f"vision-{name}/{SCORES}"] = {
                    **score(run, self.gold, done), "not_finished": run.unfinished(),
                    "text_on_the_same_companies": self.text_scores(name, done),
                    "picture_facts": _pictures(Records(run), self.gold, done)}
        files[WINNER] = {**chosen, "not_finished": missing,
                         "gold_sha256": self._hashes(self.gold.files, self.gold.files[0].parent),
                         "run_sha256": inputs}
        return files

    def text_scores(self, name: str, companies: list[int]) -> dict:
        """The scores of a text run over some of its companies."""
        return _score(_tables(_parts(Records(self.run(name)), self.gold, companies), companies))

    @staticmethod
    def _hashes(paths: Iterable[Path], base: Path) -> dict[str, str]:
        return {str(path.relative_to(base)): hashlib.sha256(path.read_bytes()).hexdigest()
                for path in sorted(paths) if path.name != SCORES}


def models_out(rule: Rule, prices: Prices) -> dict[str, str]:
    """T name -> why the price list says that the model cannot run."""
    out = {}
    for name, model in rule.models.items():
        try:
            prices.check(model, structured=True, image=True)
        except ValueError as error:
            out[name] = f"out: {error}"
    return out


def as_text(data: dict) -> str:
    return json.dumps(data, ensure_ascii=False, indent=1) + "\n"
