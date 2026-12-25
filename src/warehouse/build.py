"""Build the warehouse: python -m src.warehouse.build --facts DIR --out FILE.duckdb [--check]

DIR holds 1 JSONL file per table of schema.sql, named <table>.jsonl. The file is always built from nothing, in
a temporary directory beside FILE, and replaces FILE only when the whole load succeeds. Dropped records are
printed and do not change the exit code; a failed load exits with 1 and leaves FILE as it was.

--check looks for rows with no parent. DuckDB has no `PRAGMA foreign_key_check` (that is SQLite): it enforces a
declared foreign key when a row is inserted. So --check reads every declared foreign key from the DuckDB catalog
and runs 1 query for each that finds the child rows with no parent. Any such row is an error, exit code 1.
"""
from __future__ import annotations

import argparse
import os
import sys
import tempfile
from pathlib import Path

import duckdb

from src.warehouse.load import ForeignKey, LoadError, LoadReport, foreign_keys, load


def count_orphans(con: duckdb.DuckDBPyConnection, link: ForeignKey) -> int:
    """How many rows of the child table have a full foreign key that matches no parent row."""
    given = " AND ".join(f"child.{column} IS NOT NULL" for column in link.columns)
    match = " AND ".join(
        f"parent.{theirs} = child.{mine}" for mine, theirs in zip(link.columns, link.parent_columns)
    )
    query = (
        f"SELECT count(*) FROM {link.table} child WHERE {given} "
        f"AND NOT EXISTS (SELECT 1 FROM {link.parent} parent WHERE {match})"
    )
    return con.execute(query).fetchone()[0]


def check_links(con: duckdb.DuckDBPyConnection) -> int:
    """Raise LoadError if a declared foreign key has an orphan; else return how many foreign keys were checked."""
    links = foreign_keys(con)
    if not links:
        raise LoadError("the database declares no foreign key")
    counts = [(link, count_orphans(con, link)) for link in links]
    if bad := [
        f"{link.table} ({', '.join(link.columns)}): {count} rows with no {link.parent}" for link, count in counts if count
    ]:
        raise LoadError("\n".join(bad))
    return len(links)


def build(facts: Path, out: Path, check: bool = False) -> LoadReport:
    out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=out.parent, prefix=".warehouse-") as work:
        draft = Path(work) / "draft.duckdb"
        with duckdb.connect(str(draft)) as con:
            report = load(con, facts)
            if check:
                check_links(con)
        os.replace(draft, out)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Build the DuckDB warehouse from JSONL fact files.")
    parser.add_argument("--facts", type=Path, required=True, help="directory with the <table>.jsonl files")
    parser.add_argument("--out", type=Path, required=True, help="DuckDB file to write; an old one is replaced")
    parser.add_argument("--check", action="store_true", help="also look for rows with no parent")
    args = parser.parse_args(argv)
    try:
        report = build(args.facts, args.out, args.check)
    except LoadError as error:
        print(f"load failed, {args.out} not written:\n{error}", file=sys.stderr)
        return 1
    print(report)
    if args.check:
        print("foreign key check: no orphan")
    return 0


if __name__ == "__main__":
    sys.exit(main())
