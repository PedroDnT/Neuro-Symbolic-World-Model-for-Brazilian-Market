"""Check the committed page store. Exit 1 and print each problem when a rule is broken.

Every line of every .jsonl file is a page record: all fields with their type, a text that
is not empty, a hash that matches it, the company of the file name, pages in order.
With --universe: 1 file and 1 index row per company and no other file, the filing of the
universe, a page count that matches the file, picture pages that are stored pages, and a
reason for each company with no page.

Run: python -m src.pages.check store/pages [--universe store/universe_round1.csv]
"""
from __future__ import annotations

import argparse
import csv
import sys
from pathlib import Path

from src.pages.store import INDEX_NAME, PAGE_FIELDS, STATUSES, pages_path, read_index, read_pages, text_hash


def check_file(path: Path) -> list[str]:
    try:
        records = read_pages(path)
    except ValueError as exc:
        return [f"{path.name}: not JSON lines: {exc}"]
    problems, last_page = [], 0
    for number, record in enumerate(records, start=1):
        where = f"{path.name} line {number}"
        bad = [key for key, kind in PAGE_FIELDS.items() if not isinstance(record, dict) or type(record.get(key)) is not kind]
        if bad:
            problems.append(f"{where}: missing or wrong type: {', '.join(bad)}")
            continue
        if text_hash(record["text"]) != record["text_sha256"]:
            problems.append(f"{where}: the hash does not match the text")
        if not record["text"].strip():
            problems.append(f"{where}: empty text")
        if str(record["cd_cvm"]) != path.stem:
            problems.append(f"{where}: company {record['cd_cvm']} in the file of {path.stem}")
        if record["page"] <= last_page:
            problems.append(f"{where}: page {record['page']} after page {last_page}")
        last_page = record["page"]
    return problems


def check_universe(directory: Path, universe_csv: Path) -> list[str]:
    with open(universe_csv, encoding="utf-8", newline="") as handle:
        universe = {int(row["cd_cvm"]): row for row in csv.DictReader(handle)}
    index = read_index(directory)
    files = {path.stem for path in directory.glob("*.jsonl")}
    problems = [f"no company in {universe_csv}"] if not universe else []
    problems += [f"{stem}.jsonl: not a company of the universe" for stem in sorted(files - set(map(str, universe)))]
    problems += [f"{INDEX_NAME}: company {code} is not in the universe" for code in sorted(set(index) - set(universe))]
    for code, company in universe.items():
        row = index.get(code)
        if str(code) not in files or row is None:
            problems.append(f"company {code}: no .jsonl file or no row in {INDEX_NAME}")
            continue
        try:
            records = read_pages(pages_path(directory, code))
        except ValueError:
            continue  # check_file reports it
        filing = (company["id_doc"], company["version"], company["received"])
        filings = {tuple(str(record.get(key)) for key in ("id_doc", "version", "received")) for record in records}
        if filings - {filing} or (row["id_doc"], row["version"], row["received"]) != filing:
            problems.append(f"company {code}: the filing is not the one of the universe")
        if row["pages_located"] != str(len(records)):
            problems.append(f"company {code}: {len(records)} pages, but {row['pages_located']} in {INDEX_NAME}")
        unstored = set((row["picture_pages"] or "").split()) - {str(record.get("page")) for record in records}
        if unstored:
            problems.append(f"company {code}: picture pages that are not stored: {', '.join(sorted(unstored))}")
        if row["status"] not in STATUSES or (row["status"] == "ok") != bool(records):
            problems.append(f"company {code}: status {row['status']!r} with {len(records)} pages")
        if not records and not row["reason"].strip():
            problems.append(f"company {code}: no page and no reason")
    return problems


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check the committed page store.")
    parser.add_argument("directory", type=Path)
    parser.add_argument("--universe", type=Path)
    options = parser.parse_args(arguments)
    files = sorted(options.directory.glob("*.jsonl"))
    problems = [] if files else [f"no .jsonl file in {options.directory}"]
    for path in files:
        problems += check_file(path)
    if options.universe:
        problems += check_universe(options.directory, options.universe)
    for problem in problems:
        print(problem, file=sys.stderr)
    if problems:
        return 1
    print(f"ok: {len(files)} files, {sum(len(read_pages(path)) for path in files)} pages")
    for code, row in read_index(options.directory).items():
        if row["status"] != "ok":
            print(f"no page: {code} {row['name']}: {row['status']}: {row['reason']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
