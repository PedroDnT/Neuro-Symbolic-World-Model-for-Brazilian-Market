"""Run the joined questions on the linked store and compare the answers with the stored ones.

    python -m src.trustee.questions store/linked [--facts store/final/facts] [--write]

The store is built in a temporary file from the facts of round 1 (--facts), <linked>/cvm and <linked>/trustee. Then the
SQL of each question of <linked>/questions.json runs. The file has a note and a list of questions: id, question, sql (1
string for each line) and answer (1 object for each row). An amount is stored as a decimal string and a date as
YYYY-MM-DD. The SQL must order its rows.

It exits with 1 when an answer differs, when an answer has no row, or when the store or a query fails. --write stores
the answers in place of the old ones, and also refuses an answer with no row.
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import duckdb

from src.linked.build import build
from src.warehouse.load import LoadError

QUESTIONS_NAME = "questions.json"
DIRECTORIES = ("cvm", "trustee")
Answer = list[dict[str, Any]]


class QuestionError(Exception):
    """The file of the questions cannot be used, or an answer has no row."""


def stored(value: Any) -> Any:
    """A value of the store as JSON has it."""
    if isinstance(value, Decimal):
        return format(value.normalize(), "f")
    if isinstance(value, date):
        return value.isoformat()
    return [stored(one) for one in value] if isinstance(value, list) else value


def ask(con: duckdb.DuckDBPyConnection, sql: list[str]) -> Answer:
    found = con.execute("\n".join(sql))
    columns = [column[0] for column in found.description]
    return [dict(zip(columns, map(stored, row))) for row in found.fetchall()]


def answers(linked: Path, facts: Path, questions: list[dict[str, Any]]) -> list[Answer]:
    """The answer to each question on a new store."""
    with tempfile.TemporaryDirectory(prefix="linked-questions-") as work:
        path = Path(work) / "linked.duckdb"
        build([facts, *(linked / name for name in DIRECTORIES)], path, check=True)
        with duckdb.connect(str(path), read_only=True) as con:
            found = [ask(con, question["sql"]) for question in questions]
    if empty := [question["id"] for question, answer in zip(questions, found) if not answer]:
        raise QuestionError(f"no row in the answer to {', '.join(empty)}")
    return found


def differences(old: Answer, new: Answer) -> list[str]:
    lines = [f"  stored, not found: {json.dumps(row, ensure_ascii=False)}" for row in old if row not in new]
    lines += [f"  found, not stored: {json.dumps(row, ensure_ascii=False)}" for row in new if row not in old]
    return lines or ["  the same rows in another order or number"]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run the joined questions on the linked store.")
    parser.add_argument("linked", type=Path, help=f"the directory with cvm/, trustee/ and {QUESTIONS_NAME}")
    parser.add_argument("--facts", type=Path, default=Path("store/final/facts"), help="the facts of src/warehouse")
    parser.add_argument("--write", action="store_true", help="store the answers and do not compare them")
    args = parser.parse_args(argv)
    path = args.linked / QUESTIONS_NAME
    try:
        content = json.loads(path.read_text(encoding="utf-8"))
        questions = content["questions"]
        if not questions:
            raise QuestionError(f"{path} has no question")
        found = answers(args.linked, args.facts, questions)
    except (OSError, ValueError, KeyError, LoadError, QuestionError, duckdb.Error) as error:
        print(f"no answers: {type(error).__name__}: {error}", file=sys.stderr)
        return 1

    wrong = 0
    for question, answer in zip(questions, found):
        if args.write:
            question["answer"] = answer
        same = question.get("answer") == answer
        wrong += not same
        print(f"{'ok' if same else 'DIFFERENT'} {question['id']}: {len(answer)} rows. {question['question']}")
        if not same:
            print("\n".join(differences(question.get("answer") or [], answer)))
    if args.write:
        path.write_text(json.dumps(content, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(questions)} questions, {wrong} with another answer" + (", answers written" if args.write else ""))
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
