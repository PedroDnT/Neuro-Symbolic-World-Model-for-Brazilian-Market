"""Read the obligations of the filings of store/obligations with a model, and score the replies against the key.

    python -m src.obligations.run --dry-run --prices FILE MODEL...
    python -m src.obligations.run --out DIR --cap 2 MODEL...
    python -m src.obligations.run --out DIR --score

A model reads the whole notes: 1 call for a filing, and a 2nd one when the check refused something. What the check
proved in the first reply stays. Every reply is saved in DIR/<model>/<id_doc>.json before it is used. A filing that
is done is skipped, a failed one is tried again. All models share DIR/ledger.json and the cap. --store DIR names another key.
docs/BENCHMARK_OBLIGATIONS.md has the rule of the score.
Exit code: 0 done, 1 a filing failed, 2 wrong arguments, 3 stopped by the cap, the ledger or the key.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from decimal import Decimal
from fractions import Fraction
from pathlib import Path
from typing import Any, Iterable, Optional

from src.extraction_v2.cli import STOP, Meter, _message
from src.extraction_v2.client import MAX_OUTPUT_TOKENS, OVERHEAD_TOKENS, CallError, Client
from src.extraction_v2.cost import Ledger, Prices, text_token_bound
from src.extraction_v2.readers import Page, model_input
from src.extraction_v2.writer import read_json, write_json
from src.obligations.check import Checked, check
from src.obligations.gold import STORE, Filing, _facts, filings, read_pages
from src.obligations.schemas import INSTRUCTIONS, PROMPT_VERSION, QUESTIONS, Obligations

EFFORT = "low"
MAX_RETRY_BYTES = 16_000
RETRY = """
=== items of your last answer that failed a check ===
Each line below is 1 problem of your last answer for these pages. An item or a maturity is counted from 0. Read the
pages again. In items and lease_maturities, give only the corrected form of what failed, and what is still missing.
Leave an item out when the pages do not support it. Give all the answers again.
"""


# --- the calls -----------------------------------------------------------------------------------


def retry_text(reply: Obligations, problems: list[str]) -> str:
    text = RETRY
    for problem in problems:
        words = problem.split()
        item = None
        if words[0] == "item":
            item = reply.items[int(words[1])]
        elif words[:2] == ["lease", "maturity"]:
            item = reply.lease_maturities[int(words[2].rstrip(":"))]
        line = f"- {problem}{'' if item is None else ' | ' + item.model_dump_json(exclude_none=True)}\n"
        line = " ".join(line.replace("===", "=").split()) + "\n"
        if len((text + line).encode("utf-8")) > MAX_RETRY_BYTES:
            break
        text += line
    return text


def model_dir(out: Path, model: str) -> Path:
    return out / model.replace("/", "--")


def read_filing(filing: Filing, model: str, out: Path, ledger: Ledger, prices: Prices, store: Path = STORE,
                http_client: Any = None) -> tuple[str, Optional[BaseException]]:
    """Read 1 filing. Return its status, and the error that must stop everything, if any."""
    path = model_dir(out, model) / f"{filing.id_doc}.json"
    earlier = read_json(path) if path.exists() else None
    if earlier and earlier["status"] == "ok":
        return "done before", None
    pages = read_pages(filing, store / "pages")
    meter, text = Meter(ledger), model_input(pages)
    client = Client(model, meter, prices, effort=EFFORT, http_client=http_client)
    run = {"id_doc": filing.id_doc, "company": filing.name, "model": model, "effort": EFFORT,
           "prompt_version": PROMPT_VERSION, "retry_sha256": hashlib.sha256(RETRY.encode()).hexdigest(),
           "input_sha256": hashlib.sha256(text.encode()).hexdigest(), "status": "failed", "calls": earlier["calls"] if earlier else []}

    def call(content: str) -> Obligations:
        note = {"time": datetime.now(timezone.utc).isoformat(timespec="seconds"), "error": None, "value": None}
        meter.take()
        try:
            reply = client.extract(Obligations, INSTRUCTIONS, content)
            if reply.value is None:
                raise CallError("the model refused")
            note |= {"model_reported": reply.model, "provider": reply.provider, "value": reply.value.model_dump()}
            return reply.value
        except BaseException as error:
            note["error"] = _message(error)
            raise
        finally:
            if booked := meter.take():
                run["calls"].append({**note, **booked})
                write_json(path, run)

    try:
        first = call(text)
        run["status"] = "ok"
        write_json(path, run)
        problems = check(first, pages, reference_date=filing.reference_date).problems
        if problems:
            call(text + "\n" + retry_text(first, problems))
    except STOP as error:
        return run["status"], error
    except CallError:
        pass  # the file has the message; a good first reply stays
    return run["status"], None


def worst_case(model: str, prices: Prices, store: Path = STORE) -> Decimal:
    from openai.lib._pydantic import to_strict_json_schema

    schema = json.dumps({"type": "json_schema", "json_schema": {
        "name": "Obligations", "strict": True, "schema": to_strict_json_schema(Obligations)}}, indent=2, ensure_ascii=False)
    total = Decimal(0)
    for filing in filings(store).values():
        text = model_input(read_pages(filing, store / "pages"))
        tokens = sum(map(text_token_bound, (INSTRUCTIONS, schema, text))) + OVERHEAD_TOKENS
        for more in (0, MAX_RETRY_BYTES + 1):
            total += prices.rates(model, tokens + more).worst(text_tokens=tokens + more, output_tokens=MAX_OUTPUT_TOKENS)
    return total


# --- the score -----------------------------------------------------------------------------------


def settle_run(run: dict, pages: Iterable[Page], filing: Filing) -> tuple[dict[str, str], set[tuple], int]:
    """The answers and the proven facts of a run, and how many items the check refused in its last reply."""
    pages, facts, answers, refused = list(pages), set(), {}, 0
    for call in run["calls"]:
        if call["value"] is None:
            continue
        reading = Obligations.model_validate(call["value"])
        checked: Checked = check(reading, pages, reference_date=filing.reference_date)
        facts |= {key for key, _ in _facts(checked)}
        bad = {problem.split(":")[0] for problem in checked.problems if problem.startswith("answer ")}
        answers |= {one.kind: "not_found" if f"answer {one.kind}" in bad else one.answer for one in reading.answers}
        refused = sum(problem.startswith(("item ", "lease maturity ")) for problem in checked.problems)
    # A kind with a proven amount is found, and a kind with none is not, whatever the model says.
    amounts = {key[0] for key in facts if key[1] != "term_days"}
    return {kind: "found" if kind in amounts else "stated_none" if answers.get(kind) == "stated_none" else "not_found"
            for kind in QUESTIONS}, facts, refused


def _same(gold: tuple, given: tuple) -> bool:
    if gold[0] != "lease_maturity" or given[0] != "lease_maturity":
        return gold == given
    amount, other = Decimal(gold[-1]), Decimal(given[-1])
    return gold[:-1] == given[:-1] and abs(amount - other) * 100 <= abs(amount)


def pair(gold: set[tuple], given: set[tuple], instead: dict[tuple, list[tuple]] = {}, aside: Iterable[tuple] = ()) -> dict:
    """Each gold fact is right or missing, and each given fact is right, wrong or not scored."""
    right = {one for one in given if any(_same(fact, one) for fact in gold)}
    covered = {fact for fact in gold if any(_same(fact, one) for one in given)}
    for other, facts in instead.items():
        if other in given:
            right.add(other)
            covered |= set(facts) & gold
    skipped = {one for one in given - right if any(_same(fact, one) for fact in aside)}
    return {"right": right, "wrong": given - right - skipped, "covered": covered, "missing": gold - covered}


def rates(parts: list[dict]) -> dict[str, Any]:
    right, wrong, covered, missing = (sum(len(part[name]) for part in parts) for name in ("right", "wrong", "covered", "missing"))
    precision = Fraction(right, right + wrong) if right + wrong else Fraction(not missing)
    recall = Fraction(covered, covered + missing) if covered + missing else Fraction(1)
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else Fraction(0)
    return {"in_key": covered + missing, "covered": covered, "wrong": wrong, "precision": precision, "recall": recall, "f1": f1}


def key_of(store: Path, id_doc: int) -> tuple[dict[str, str], set[tuple], dict[tuple, list[tuple]]]:
    settled = read_json(store / "settled" / f"{id_doc}.json")
    facts, instead = {tuple(one["fact"]) for one in settled["agreed"]}, {}
    for one in settled["decided"]:
        take = one["decision"]["take"]
        if take in ("keep", "add"):
            facts.add(tuple(one["fact"]))
        elif take == "accept_instead":
            instead[tuple(one["fact"])] = [tuple(fact) for fact in one["decision"]["instead_of"]]
    return settled["answers"], facts, instead


def score(out: Path, store: Path = STORE) -> dict[str, Any]:
    scores = {}
    asides = read_json(store / "set_aside.json")
    for directory in sorted(path for path in out.iterdir() if path.is_dir()):
        parts, kinds, details, refused, cost, failed = defaultdict(list), defaultdict(list), {}, 0, Decimal(0), []
        same_answers = 0
        for filing in filings(store).values():
            path = directory / f"{filing.id_doc}.json"
            run = read_json(path) if path.exists() else {"status": "failed", "calls": []}
            cost += sum((Decimal(call["cost_usd"]) for call in run["calls"]), Decimal(0))
            if run["status"] != "ok":
                failed.append(filing.id_doc)
            answers, facts, bad = settle_run(run, read_pages(filing, store / "pages"), filing)
            refused += bad
            want, gold, instead = key_of(store, filing.id_doc)
            same_answers += sum(answers[kind] == want[kind] for kind in QUESTIONS)
            aside = [tuple(fact) for fact in asides.get(str(filing.id_doc), [])]
            found = pair({(kind,) for kind in QUESTIONS if want[kind] == "found"}, {(kind,) for kind in QUESTIONS if answers[kind] == "found"})
            parts["questions"].append(found)
            lease = {fact for fact in gold if fact[0] == "lease_maturity"}
            for name, mine, theirs in (("facts", gold - lease, {one for one in facts if one[0] != "lease_maturity"}),
                                       ("lease_maturities", lease, {one for one in facts if one[0] == "lease_maturity"})):
                part = pair(mine, theirs, instead, aside)
                parts[name].append(part)
                if name == "facts":
                    for kind in (*QUESTIONS, "other"):
                        kinds[kind].append({one: {fact for fact in part[one] if fact[0] == kind} for one in part})
                if part["wrong"] or part["missing"]:
                    details.setdefault(str(filing.id_doc), {})[name] = {
                        one: sorted((list(fact) for fact in part[one]), key=str) for one in ("wrong", "missing")}
        table = {name: rates(parts[name]) for name in ("questions", "facts", "lease_maturities")}
        scores[directory.name] = {
            "score": sum((one["f1"] for one in table.values()), Fraction(0)) / 3, "failed": failed, "cost_usd": cost,
            "same_answers": f"{same_answers} of {len(filings(store)) * len(QUESTIONS)}", "refused_by_the_check": refused,
            **table, "kinds": {kind: rates(value) for kind, value in kinds.items()}, "differences": details}
    return scores


def together(out: Path, store: Path = STORE) -> dict[str, Any]:
    """The facts that at least 1 model gives, and those that all models give. The maturities of leases are not in it."""
    directories, parts = sorted(path for path in out.iterdir() if path.is_dir()), {"any": [], "all": []}
    asides = read_json(store / "set_aside.json")
    for filing in filings(store).values():
        pages, given = read_pages(filing, store / "pages"), []
        for directory in directories:
            path = directory / f"{filing.id_doc}.json"
            facts = settle_run(read_json(path), pages, filing)[1] if path.exists() else set()
            given.append({fact for fact in facts if fact[0] != "lease_maturity"})
        _, gold, instead = key_of(store, filing.id_doc)
        gold = {fact for fact in gold if fact[0] != "lease_maturity"}
        aside = [tuple(fact) for fact in asides.get(str(filing.id_doc), [])]
        parts["any"].append(pair(gold, set.union(*given), instead, aside))
        parts["all"].append(pair(gold, set.intersection(*given), instead, aside))
    return {name: rates(value) for name, value in parts.items()}


def _plain(value: Any) -> Any:
    if isinstance(value, Fraction):
        return f"{float(value):.3f}"
    if isinstance(value, Decimal):
        return format(value, "f")
    return {name: _plain(one) for name, one in value.items()} if isinstance(value, dict) else value


def main(arguments: Optional[list[str]] = None, *, http_client: Any = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m src.obligations.run", description=__doc__.split("\n")[0])
    parser.add_argument("models", nargs="*")
    parser.add_argument("--store", type=Path, default=STORE)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--cap", type=Decimal, help="US$: the most that DIR/ledger.json may reach")
    parser.add_argument("--prices", type=Path)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--score", action="store_true")
    parser.add_argument("--workers", type=int, default=6)
    given = parser.parse_args(arguments)
    if given.score:
        if not given.out:
            parser.error("--score needs --out")
        result, both = _plain(score(given.out, given.store)), _plain(together(given.out, given.store))
        write_json(given.out / "score.json", {**result, "together": both})
        for model, one in result.items():
            print(model, one["score"], {name: one[name] for name in ("questions", "facts", "lease_maturities")}, one["cost_usd"], one["failed"])
        print("together", both)
        return 0
    if not given.models or (given.dry_run and not given.prices) or (not given.dry_run and not (given.out and given.cap)):
        parser.error("give the models, with --dry-run and --prices, or with --out and --cap")
    prices = Prices.load(given.prices) if given.prices else Prices.fetch(http_client=http_client)
    total = Decimal(0)
    for model in given.models:
        prices.check(model, structured=True)
        total += (worst := worst_case(model, prices, given.store))
        print(f"{model}: worst case US$ {worst:.4f}")
    print(f"all: worst case US$ {total:.4f}")
    if given.dry_run:
        return 0
    given.out.mkdir(parents=True, exist_ok=True)
    prices.save(given.out / "prices.json")
    ledger, stops, bad = Ledger(given.out / "ledger.json", given.cap), [], []

    def one(job: tuple[str, Filing]) -> None:
        if stops:
            return
        status, stop = read_filing(job[1], job[0], given.out, ledger, prices, given.store, http_client=http_client)
        if stop is not None:
            stops.append(stop)
        if status == "failed":
            bad.append(job)
        print(f"{job[0]} {job[1].id_doc} {job[1].name}: {status}", flush=True)

    with ThreadPoolExecutor(max_workers=given.workers) as pool:
        list(pool.map(one, [(model, filing) for model in given.models for filing in filings(given.store).values()]))
    print(f"spent: US$ {ledger.spent_usd}")
    if stops:
        print(_message(stops[0]), file=sys.stderr)
        return 3
    return int(bool(bad))


if __name__ == "__main__":
    sys.exit(main())
