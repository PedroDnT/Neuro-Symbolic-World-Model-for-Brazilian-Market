"""The answer key of the obligations outside the loan note: its pages, its 2 readings and the decisions.

    python -m src.obligations.gold pages <directory>       store the pages again from <directory>/<id_doc>.pdf
    python -m src.obligations.gold check <file>...         every problem of a reading
    python -m src.obligations.gold compare                 write settled/ and disagreements.json

store/obligations/README.md describes the files. Nothing here calls a model or the network.
Exit code: 0 good, 1 a problem, 2 wrong arguments.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import sys
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal, Optional

from pydantic import ConfigDict, ValidationError

from src.extraction_v2.check import declared_units
from src.extraction_v2.readers import Page
from src.extraction_v2.writer import write_json
from src.obligations.check import Checked, check
from src.obligations.schemas import QUESTIONS, Obligations
from src.pages.locate import locate
from src.pages.store import text_hash

STORE = Path(__file__).resolve().parents[2] / "store" / "obligations"
READERS = ("A", "B")
# Wider than src/pages/locate.py on purpose: the key must also show what the page filter misses.
CANDIDATE = re.compile(
    r"arrendament|risco sacado|for[fj]ait|confirming|conv[êe]nios?\b|receb[íi]veis|direitos credit[óo]rios|\bFIDC|"
    r"(?:cess[ãa]o|desconto|antecipa[çc][ãa]o) de (?:cr[ée]dito|duplicata|cart|t[íi]tulo)|"
    r"m[úu]tuo|fian[çc]a|\bava(?:l|is)\b|seguros?[ -]garantia|garantias? (?:prestad|concedid|corporativ|banc[áa]ri)|"
    r"garantidora|contraprestaç[ãa]o contingente|(?:pagar|obriga[çc]).{0,40}aquisi[çc]|parcelas? (?:retid|contingente)|"
    r"op[çc][ãa]o de venda|recompra|a[çc][õo]es preferenciais|convers[íi]ve|total return|participa[çc][ãa]o \(SCP|\bSCPs?\b",
    re.I | re.S,
)


@dataclass(frozen=True)
class Filing:
    id_doc: int
    cd_cvm: int
    name: str
    doc_type: str
    reference_date: date
    first_page: int  # the page of the file that is page 1 of the notes
    last_page: int
    sha256: str


class Reading(Obligations):
    model_config = ConfigDict(extra="forbid", strict=True)

    reader: Literal["A", "B"]
    id_doc: int
    notes: list[str]  # doubts of the reader, 1 sentence each


def filings(store: Path = STORE) -> dict[int, Filing]:
    with open(store / "filings.csv", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    return {int(row["id_doc"]): Filing(
        int(row["id_doc"]), int(row["cd_cvm"]), row["name"], row["doc_type"], date.fromisoformat(row["reference_date"]),
        int(row["first_page"]), int(row["last_page"]), row["sha256"]) for row in rows}


def read_pages(filing: Filing, directory: Path) -> list[Page]:
    pages = []
    for line in (directory / f"{filing.id_doc}.jsonl").read_text(encoding="utf-8").splitlines():
        record = json.loads(line)
        if text_hash(record["text"]) != record["text_sha256"]:
            raise ValueError(f"{filing.id_doc}, page {record['page']}: the hash does not match the text")
        pages.append(Page(cd_cvm=filing.cd_cvm, id_doc=filing.id_doc, page=record["page"], text_layer=record["text"],
                          model_text=record["text"]))
    return pages


def cited(store: Path, id_doc: int) -> set[int]:
    """The pages that the readings of a filing name."""
    found = set()
    for path in (store / "readings").glob(f"{id_doc}/[AB].json"):
        reading = json.loads(path.read_text(encoding="utf-8"))
        found |= {one["page"] for name in ("answers", "items", "lease_maturities") for one in reading[name] if one["page"]}
    return found


def store_pages(files: Path, store: Path = STORE, out: Optional[Path] = None, everything: bool = False) -> None:
    from src.extraction.sources import _pdf_pages

    out = out or store / "pages"
    out.mkdir(parents=True, exist_ok=True)
    for filing in filings(store).values():
        data = (files / f"{filing.id_doc}.pdf").read_bytes()
        if hashlib.sha256(data).hexdigest() != filing.sha256:
            raise ValueError(f"{filing.id_doc}.pdf is not the file of filings.csv")
        texts = _pdf_pages(data)[filing.first_page - 1:filing.last_page]
        keep = set(locate(texts, filing.reference_date.year)) | cited(store, filing.id_doc) | {
            number for number, text in enumerate(texts, start=1) if CANDIDATE.search(text) or declared_units(text)}
        lines = [json.dumps({"id_doc": filing.id_doc, "cd_cvm": filing.cd_cvm, "page": number, "text": text,
                             "text_sha256": text_hash(text)}, ensure_ascii=False) + "\n"
                 for number, text in enumerate(texts, start=1) if text.strip() and (everything or number in keep)]
        (out / f"{filing.id_doc}.jsonl").write_text("".join(lines), encoding="utf-8", newline="\n")
        print(f"{filing.id_doc} {filing.name}: {len(lines)} of {len(texts)} pages")


def check_file(path: Path, store: Path = STORE, pages: Optional[Path] = None) -> tuple[Reading, Checked]:
    reading = Reading.model_validate_json(path.read_text(encoding="utf-8"))
    filing = filings(store)[reading.id_doc]
    return reading, check(Obligations(**{name: getattr(reading, name) for name in Obligations.model_fields}),
                          read_pages(filing, pages or store / "pages"), reference_date=filing.reference_date)


# --- the comparison ------------------------------------------------------------------------------


def _facts(checked: Checked) -> list[tuple[tuple, dict[str, Any]]]:
    """Every proven fact as (what is compared, what the owner sees). recorded is compared as a small difference only."""
    facts = [((*one.key[:2], _plain(one.value)), {**one.item.model_dump(), "value": _plain(one.value)})
             for one in checked.obligations]
    for one in checked.lease_maturities:
        period = ([one.from_months, one.to_months] if one.period_basis == "relative" else [one.first_year, one.last_year])
        facts.append((("lease_maturity", one.amount_basis, one.period_basis, *period, _plain(one.amount_brl)), {
            "page": one.page, "quote": one.quote, "period_label": one.period_label, "value": _plain(one.amount_brl)}))
    return facts


def _plain(value: Optional[Decimal]) -> Optional[str]:
    return None if value is None else format(value.normalize(), "f")


def compare(a: tuple[Reading, Checked], b: tuple[Reading, Checked]) -> dict[str, Any]:
    """What both readings give, and every question that is left for the owner."""
    left = _facts(b[1])
    agreed, only_a = [], []
    for key, fact in _facts(a[1]):
        match = next((other for other in left if other[0] == key and other[1]["page"] == fact["page"]), None) or next(
            (other for other in left if other[0] == key), None)
        if match is None:
            only_a.append((key, fact))
            continue
        left.remove(match)
        differs = {name: [fact[name], match[1][name]] for name in ("source", "recorded") if fact.get(name) != match[1].get(name)}
        agreed.append({"fact": list(key), **fact, **({"differs": differs} if differs else {})})
    answers = [{answer.kind: answer for answer in one[0].answers} for one in (a, b)]
    same = {kind: answers[0][kind].answer for kind in QUESTIONS if answers[0][kind].answer == answers[1][kind].answer}
    return {
        "answers": {kind: same.get(kind) for kind in QUESTIONS},
        "agreed": agreed,
        "questions": {
            "answers": {kind: [one[kind].model_dump() for one in answers] for kind in QUESTIONS if kind not in same},
            "only_in_A": [{"fact": list(key), **fact} for key, fact in only_a],
            "only_in_B": [{"fact": list(key), **fact} for key, fact in left],
        },
    }


def settle(found: dict[str, Any], decisions: list[dict[str, Any]]) -> list[str]:
    """Move every decided question of `compare` into the key. Returns the decisions that decide nothing."""
    unused, questions, taken = [], found["questions"], []
    for decision in decisions:
        fact, take = decision["fact"], decision["take"]
        if take not in ("keep", "leave_out", "accept_instead") or (take == "accept_instead") != ("instead_of" in decision):
            raise ValueError(f"not a decision: {decision}")
        side = next((questions[name] for name in ("only_in_A", "only_in_B")
                     if any(one["fact"] == fact for one in questions[name])), None)
        if side is not None:
            one = next(one for one in side if one["fact"] == fact)
            side.remove(one)
            taken.append({**one, "decision": {name: value for name, value in decision.items() if name != "fact"}})
            continue
        one = next((one for one in found["agreed"] if one["fact"] == fact and "recorded" in one.get("differs", {})), None)
        if one is None or "recorded" not in decision:
            unused.append(str(fact))
            continue
        one["recorded"] = decision["recorded"]
        one["decision"] = {name: value for name, value in decision.items() if name != "fact"}
    kept = [one for one in found["agreed"] + taken if one.get("decision", {}).get("take") != "leave_out"]
    unused += [f"{other} is not in the key" for one in taken for other in one["decision"].get("instead_of", [])
               if not any(fact["fact"] == other for fact in kept)]
    # An answer that the readers do not share follows from the facts, when no fact of that kind is still open.
    still = {one["fact"][0] for name in ("only_in_A", "only_in_B") for one in questions[name]}
    for kind in [kind for kind in questions["answers"] if kind not in still and any(one["fact"][0] == kind for one in taken)]:
        given = questions["answers"].pop(kind)
        found["answers"][kind] = "found" if any(one["fact"][0] == kind for one in kept) else next(
            one["answer"] for one in given if one["answer"] != "found")
    found["decided"] = taken
    return unused


def compare_files(store: Path = STORE) -> list[str]:
    problems, open_questions = [], {}
    path = store / "decisions.json"
    decisions = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    for filing in filings(store).values():
        paths = [store / "readings" / str(filing.id_doc) / f"{reader}.json" for reader in READERS]
        if missing := [path.name for path in paths if not path.is_file()]:
            problems.append(f"{filing.id_doc}: no {' and no '.join(missing)}")
            continue
        both = [check_file(path, store) for path in paths]
        if bad := [f"{path.name} has {len(one[1].problems)} problems" for path, one in zip(paths, both) if one[1].problems]:
            problems.append(f"{filing.id_doc}: not compared, {' and '.join(bad)}")
            continue
        found = compare(*both)
        problems += [f"{filing.id_doc}: decision without a question: {one}"
                     for one in settle(found, decisions.get(str(filing.id_doc), []))]
        questions = found.pop("questions")
        write_json(store / "settled" / f"{filing.id_doc}.json", {
            "id_doc": filing.id_doc, "cd_cvm": filing.cd_cvm, "company": filing.name,
            "reference_date": filing.reference_date.isoformat(),
            **{f"{path.stem}_sha256": hashlib.sha256(path.read_bytes()).hexdigest() for path in paths}, **found})
        if any(questions.values()):
            open_questions[str(filing.id_doc)] = {"company": filing.name, **questions}
    write_json(store / "disagreements.json", open_questions)
    return problems


def main(arguments: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m src.obligations.gold", description=__doc__.split("\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    pages = commands.add_parser("pages")
    pages.add_argument("directory", type=Path)
    pages.add_argument("--all", type=Path, metavar="OUT", help="write every page to OUT, not to the store")
    checks = commands.add_parser("check")
    checks.add_argument("files", nargs="+", type=Path)
    checks.add_argument("--pages", type=Path, help="a directory that `pages --all` wrote")
    commands.add_parser("compare")
    given = parser.parse_args(arguments)
    if given.command == "pages":
        store_pages(given.directory, out=given.all, everything=given.all is not None)
        return 0
    problems = []
    if given.command == "compare":
        problems = compare_files()
    else:
        for path in given.files:
            try:
                _, checked = check_file(path, pages=given.pages)
            except (ValidationError, ValueError, KeyError) as error:
                problems.append(f"{path}: {error}")
                continue
            problems += [f"{path}: {problem}" for problem in checked.problems]
            print(f"{path}: {len(checked.obligations)} items, {len(checked.lease_maturities)} lease maturities proven")
    for problem in problems:
        print(problem, file=sys.stderr)
    return int(bool(problems))


if __name__ == "__main__":
    sys.exit(main())
