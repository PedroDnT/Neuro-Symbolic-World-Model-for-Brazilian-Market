"""Check the store of trustee annual reports. Exit 1 and print each problem when a rule is broken.

Every report of register.csv is of a company of the universe and has 1 state. Every report that is
fetched or no_text has a PDF hash and 1 record for each page of the PDF, with a hash that matches the
text; no other report has pages. No request came in the pause after a block, and no report was asked
for again after its PDF. When split.csv exists, it is the split that the rule of register.py gives.

Run: python -m src.trustee.check_fetch store/trustee [--universe store/universe_round1.csv]
"""
from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

from src.pages.store import read_pages, text_hash
from src.trustee.fetch import DONE, PAUSE, STATES, read_attempts, report_states
from src.trustee.register import REGISTER_NAME, SPLIT_NAME, TRUSTEES_NAME, key, read_csv, split, trustees


def check_attempts(register: list[dict], attempts: list[dict]) -> list[str]:
    problems, known, done, block = [], {key(row) for row in register}, set(), None
    for number, row in enumerate(attempts, start=1):
        where, time = f"attempt {number}", datetime.fromisoformat(row["time"])
        if key(row) not in known:
            problems.append(f"{where}: {key(row)} is not in the register")
        if row["state"] not in STATES - {"not_tried"}:
            problems.append(f"{where}: unknown state {row['state']!r}")
        if key(row) in done:
            problems.append(f"{where}: {key(row)} was fetched before")
        if block and time < block + PAUSE:
            problems.append(f"{where}: a request in the pause after the block of {block.isoformat()}")
        if row["state"] in DONE:
            done.add(key(row))
        if row["state"] == "blocked":
            block = time
    return problems


def check_pages(path: Path, report: dict, attempt: dict) -> list[str]:
    """The stored pages of 1 fetched report against its attempt."""
    if not path.exists():
        return [f"{path.name}: no such file, but the report is {attempt['state']}"]
    problems, records = [], read_pages(path)
    if not re.fullmatch(r"[0-9a-f]{64}", attempt["pdf_sha256"]) or not attempt["first_bytes"].startswith("%PDF"):
        problems.append(f"{path.name}: the attempt has no PDF hash or is not a PDF")
    if not records or [record["page"] for record in records] != list(range(1, int(attempt["pages_total"] or 0) + 1)):
        problems.append(f"{path.name}: the pages are not 1 to {attempt['pages_total']}")
    owner = (report["cd_cvm"], report["protocol"], report["version"], attempt["pdf_sha256"])
    for record in records:
        where = f"{path.name} page {record['page']}"
        if tuple(str(record[field]) for field in ("cd_cvm", "protocol", "version", "pdf_sha256")) != owner:
            problems.append(f"{where}: another report or another PDF")
        if text_hash(record["text"]) != record["text_sha256"]:
            problems.append(f"{where}: the hash does not match the text")
        if record["state"] != ("ok" if record["text"].strip() else "no_text"):
            problems.append(f"{where}: state {record['state']!r} does not fit the text")
    empty = sum(record["state"] == "no_text" for record in records)
    if str(empty) != attempt["pages_without_text"] or (empty == len(records)) != (attempt["state"] == "no_text"):
        problems.append(f"{path.name}: {empty} pages without text do not fit the attempt")
    return problems


def check_split(directory: Path) -> list[str]:
    """The committed trustees and split, computed again from the stored text."""
    def plain(rows: list[dict]) -> list[dict]:
        return [{field: str(value) for field, value in row.items()} for row in rows]

    names, parts = read_csv(directory / TRUSTEES_NAME), read_csv(directory / SPLIT_NAME)
    chosen = {key(row) for row in names}
    problems = []
    # A report that a later run fetched is not part of the fixed split.
    if plain([row for row in trustees(directory) if key(row) in chosen]) != names:
        problems.append(f"{TRUSTEES_NAME}: not the names that the stored text gives")
    if sorted(plain(split(names)), key=key) != sorted(parts, key=key):
        problems.append(f"{SPLIT_NAME}: not the split that the rule gives")
    return problems


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check the store of trustee annual reports.")
    parser.add_argument("directory", type=Path)
    parser.add_argument("--universe", type=Path, default=Path("store/universe_round1.csv"))
    options = parser.parse_args(arguments)
    register, attempts = read_csv(options.directory / REGISTER_NAME), read_attempts(options.directory)
    codes = {row["cd_cvm"] for row in read_csv(options.universe)}
    problems = [] if register else ["the register is empty"]
    problems += [f"{name}: 2 rows" for name, count in Counter(map(key, register)).items() if count > 1]
    problems += [f"{key(row)}: not a company of the universe" for row in register if row["cd_cvm"] not in codes]
    problems += check_attempts(register, attempts)
    states, last = report_states(register, attempts), {key(row): row for row in attempts}
    files = {path.stem for path in (options.directory / "pages").glob("*")}
    for row in register:
        name = key(row)
        if states[name] in DONE:
            problems += check_pages(options.directory / "pages" / f"{name}.jsonl", row, last[name])
            files.discard(name)
    problems += [f"pages/{name}: not a fetched report" for name in sorted(files)]
    if (options.directory / SPLIT_NAME).exists():
        problems += check_split(options.directory)
    for problem in problems:
        print(problem, file=sys.stderr)
    if problems:
        return 1
    count = Counter(states.values())
    print(f"ok: {len(register)} reports: " + ", ".join(f"{count[state]} {state}" for state in sorted(count)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
