"""Check the store of trustee annual reports. Exit 1 and print each problem when a rule is broken.

Every report of register.csv is of a company of the universe and has 1 state. Every report that is
fetched or no_text has a source URL, a PDF hash and 1 record for each page of the PDF, with a hash that
matches the text; no other report has pages. The CVM server got no request in the pause after a block, and
an investor host got none after its block. No source was asked again for a report that it gave. A PDF of an
investor page still fits its register row, and stands for 1 report only. When split.csv exists, it is the
split that the rule of register.py gives. The last line compares the reports that both sources gave.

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
from src.trustee.fetch import (
    CVM, DONE, INVESTOR, PAUSE, STATES, deciding_attempts, document_hash, read_attempts, report_states,
)
from src.trustee.register import REGISTER_NAME, SPLIT_NAME, TRUSTEES_NAME, key, read_csv, row_misfits, split, trustees


def check_attempts(register: list[dict], attempts: list[dict]) -> list[str]:
    problems, known, done, pause, stopped = [], {key(row) for row in register}, set(), None, set()
    links = {key(row): row["link"] for row in register}
    for number, row in enumerate(attempts, start=1):
        where, time, source = f"attempt {number}", datetime.fromisoformat(row["time"]), row["source"]
        unmatched = source == INVESTOR and not row["protocol"] and row["state"] not in DONE
        if key(row) not in known and not unmatched:
            problems.append(f"{where}: {key(row)} is not in the register")
        if row["state"] not in STATES - {"not_tried"} or source not in {CVM, INVESTOR}:
            problems.append(f"{where}: unknown state {row['state']!r} or source {source!r}")
        if not row["url"] or (source == CVM and row["url"] != links.get(key(row))):
            problems.append(f"{where}: no source URL, or not the link of the register")
        if (key(row), source) in done:
            problems.append(f"{where}: {source} gave {key(row)} before")
        if source == CVM and pause and time < pause + PAUSE:
            problems.append(f"{where}: a request in the pause after the block of {pause.isoformat()}")
        if row["http_status"] and row["host"] in stopped:
            problems.append(f"{where}: a request to {row['host']} after its block")
        if row["state"] in DONE:
            done.add((key(row), source))
        if row["state"] == "blocked" and source == CVM:
            pause = time
        elif row["state"] == "blocked":
            stopped.add(row["host"])
    investor = Counter(row["pdf_sha256"] for row in attempts if row["source"] == INVESTOR and row["state"] in DONE)
    problems += [f"1 investor PDF for {count} reports: {name}" for name, count in investor.items() if count > 1]
    return problems


def check_pages(path: Path, register: list[dict], report: dict, attempt: dict) -> list[str]:
    """The stored pages of 1 fetched report against its attempt."""
    if not path.exists():
        return [f"{path.name}: no such file, but the report is {attempt['state']}"]
    problems, records = [], read_pages(path)
    is_pdf = attempt["first_bytes"].startswith("%PDF")
    if not is_pdf or not re.fullmatch(r"[0-9a-f]{64}", attempt["pdf_sha256"]):
        problems.append(f"{path.name}: the attempt has no PDF hash or is not a PDF")
    numbers, texts = [record["page"] for record in records], [record["text"] for record in records]
    if not records or numbers != list(range(1, int(attempt["pages_total"] or 0) + 1)):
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
    if document_hash(texts) != attempt["text_sha256"]:
        problems.append(f"{path.name}: the text is not the one of the attempt")
    if attempt["source"] == INVESTOR and (found := row_misfits(register, report, texts)):
        problems.append(f"{path.name}: another document than the register row: {', '.join(found)}")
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


def compare_sources(attempts: list[dict]) -> str:
    texts: dict[str, dict[str, str]] = {}
    for row in attempts:
        if row["state"] in DONE:
            texts.setdefault(key(row), {})[row["source"]] = row["text_sha256"]
    both = [pair for pair in texts.values() if len(pair) == 2]
    equal = sum(len(set(pair.values())) == 1 for pair in both)
    return f"{len(both)} reports from both sources, {equal} with equal text"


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
    states, last = report_states(register, attempts), deciding_attempts(attempts)
    files = {path.stem for path in (options.directory / "pages").glob("*")}
    for row in register:
        name = key(row)
        if states[name] in DONE:
            problems += check_pages(options.directory / "pages" / f"{name}.jsonl", register, row, last[name])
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
    print(compare_sources(attempts))
    return 0


if __name__ == "__main__":
    sys.exit(main())
