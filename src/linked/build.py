"""Build the linked store: python -m src.linked.build --inputs DIR... --out FILE.duckdb [--check]

Each DIR holds 1 JSONL file for each table of schema.sql that it has rows for, or is a directory of src/warehouse. The
directories are joined, so a row of one can point to a row of another. The file is always built from nothing, beside
FILE, and replaces FILE only when the whole load succeeds. Refused records are counted and do not change the exit code;
a failed load exits with 1 and leaves FILE as it was. --check also looks for rows that point to no row.
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

import duckdb

from src.linked.load import LoadReport, load
from src.warehouse.build import check_links
from src.warehouse.load import LoadError


def build(inputs: list[Path], out: Path, check: bool = False) -> LoadReport:
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=".linked-") as work:
        draft = Path(work) / "draft.duckdb"
        with duckdb.connect(str(draft)) as con:
            report = load(con, inputs)
            if check:
                check_links(con)
        os.replace(draft, out)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the linked DuckDB store from JSONL directories.")
    parser.add_argument("--inputs", type=Path, nargs="+", required=True, help="directories with <table>.jsonl files")
    parser.add_argument("--out", type=Path, required=True, help="DuckDB file to write; an old one is replaced")
    parser.add_argument("--check", action="store_true", help="also look for rows that point to no row")
    args = parser.parse_args(argv)
    try:
        report = build(args.inputs, args.out, args.check)
    except LoadError as error:
        print(f"load failed, {args.out} not written:\n{error}", file=sys.stderr)
        return 1
    print(report)
    if args.check:
        print("foreign key check: no orphan")
    return 0


if __name__ == "__main__":
    sys.exit(main())
