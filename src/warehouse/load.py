"""Load JSONL records into an empty DuckDB database that has the tables of schema.sql.

There are 2 kinds of bad input:
- A record that breaks its own contract, or repeats a record already read, is dropped and counted. So is a
  relative maturity bucket whose years do not follow from the reference date of its document.
- A valid record that points to a missing record, or that contradicts one, fails the whole load (LoadError),
  because the fault can be in the other record and a silent drop would hide it.
"""
from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any, NamedTuple

import duckdb
from pydantic import ValidationError

from src.warehouse.periods import calendar_years
from src.warehouse.records import CONTRACTS, FACT_TABLES, Record

SCHEMA = Path(__file__).with_name("schema.sql")
# Facts about the source that several records repeat. They must agree wherever 2 linked records both give one.
SHARED_FIELDS = ("cd_cvm", "id_doc", "version", "received")
ROWS_PER_INSERT = 500
ERRORS_SHOWN = 20


class LoadError(Exception):
    """The input as a whole cannot be loaded."""


class ForeignKey(NamedTuple):
    table: str
    columns: tuple[str, ...]
    parent: str
    parent_columns: tuple[str, ...]


@dataclass(frozen=True)
class Drop:
    table: str
    line: int
    reason: str  # the first fault, as "field: kind"; the drops are counted by it
    detail: str  # every fault of the record

    def describe(self) -> str:
        return f"dropped {self.table}.jsonl line {self.line}: {self.detail}"


@dataclass
class LoadReport:
    loaded: dict[str, int] = field(default_factory=dict)
    drops: list[Drop] = field(default_factory=list)

    def dropped(self, table: str) -> Counter[str]:
        return Counter(drop.reason for drop in self.drops if drop.table == table)

    def __str__(self) -> str:
        lines = []
        for table, loaded in self.loaded.items():
            reasons = self.dropped(table)
            lines.append(f"{table}: {loaded} loaded, {reasons.total()} dropped")
            lines += [f"  {count} x {reason}" for reason, count in sorted(reasons.items())]
        lines += [drop.describe() for drop in self.drops]
        return "\n".join(lines)


class _Item(NamedTuple):
    line: int
    record: Record
    row: dict[str, Any]


def foreign_keys(con: duckdb.DuckDBPyConnection) -> list[ForeignKey]:
    """The foreign keys that DuckDB has stored for the tables of this database."""
    found = con.execute(
        "SELECT table_name, constraint_column_names, referenced_table, referenced_column_names "
        "FROM duckdb_constraints() WHERE constraint_type = 'FOREIGN KEY' ORDER BY table_name, constraint_index"
    ).fetchall()
    return [ForeignKey(table, tuple(columns), parent, tuple(refs)) for table, columns, parent, refs in found]


def primary_key(con: duckdb.DuckDBPyConnection, table: str) -> tuple[str, ...]:
    found = con.execute(
        "SELECT constraint_column_names FROM duckdb_constraints() "
        "WHERE constraint_type = 'PRIMARY KEY' AND table_name = ?",
        [table],
    ).fetchone()
    if found is None:
        raise LoadError(f"table {table} has no primary key")
    return tuple(found[0])


def _faults(error: ValidationError) -> list[str]:
    return [": ".join([*(str(part) for part in e["loc"]), e["type"]]) for e in error.errors()]


def _read(path: Path, table: str, report: LoadReport) -> list[_Item]:
    """The valid records of a file. The invalid ones go to the report."""
    items: list[_Item] = []
    if not path.exists():
        return items
    # Bytes, so that a line ends only at a newline and not at another Unicode line separator inside a quote.
    with path.open("rb") as lines:
        for number, line in enumerate(lines, start=1):
            if not line.strip():
                continue
            try:
                record = CONTRACTS[table].model_validate(json.loads(line, parse_float=Decimal))
            except ValidationError as error:
                faults = _faults(error)
                report.drops.append(Drop(table, number, faults[0], "; ".join(faults)))
            except ValueError as error:
                report.drops.append(Drop(table, number, "invalid_json", f"invalid_json ({error})"))
            else:
                items.append(_Item(number, record, record.row()))
    return items


def _name(table: str, item: _Item, key_columns: tuple[str, ...]) -> str:
    key = ", ".join(f"{column}={item.row[column]}" for column in key_columns)
    return f"{table}.jsonl line {item.line} ({key})"


def _by_key(table: str, items: list[_Item], key_columns: tuple[str, ...], report: LoadReport) -> dict[tuple, _Item]:
    """Index the records by primary key. An equal record is dropped; a different one with the same key fails."""
    index: dict[tuple, _Item] = {}
    for item in items:
        key = tuple(item.row[column] for column in key_columns)
        first = index.setdefault(key, item)
        if first is item:
            continue
        if first.record != item.record:
            raise LoadError(f"{_name(table, item, key_columns)} contradicts line {first.line}, which has the same key")
        report.drops.append(Drop(table, item.line, "duplicate_record", f"duplicate_record of line {first.line}"))
    return index


def _link_errors(item: _Item, links: list[ForeignKey], indexes: dict[str, dict[tuple, _Item]]) -> list[str]:
    errors = []
    for link in links:
        key = tuple(item.row[column] for column in link.columns)
        if None in key:
            continue
        target = ", ".join(f"{column}={value}" for column, value in zip(link.parent_columns, key))
        parent = indexes[link.parent].get(key)
        if parent is None:
            errors.append(f"{link.parent} {target} is not in the store")
            continue
        for name in SHARED_FIELDS:
            mine, theirs = getattr(item.record, name, None), parent.row.get(name)
            if name in parent.row and hasattr(item.record, name) and mine != theirs:
                errors.append(f"{name}={mine} but {link.parent} {target} has {name}={theirs}")
    return errors


def _drop_wrong_years(indexes: dict[str, dict[tuple, _Item]], report: LoadReport) -> None:
    """Drop each relative maturity bucket whose years are not those of its months from the reference date.

    It runs after the links are checked, so each bucket has its document, and that document is of its company.
    """
    buckets = indexes["maturity_bucket"]
    for key, item in list(buckets.items()):
        row = item.row
        if row["period_basis"] != "relative":
            continue
        reference_date = indexes["document"][(row["id_doc"],)].row["reference_date"]
        if reference_date is None:
            reason = detail = "no_reference_date"
        else:
            written = (row["first_year"], row["last_year"])
            computed = calendar_years(reference_date, row["from_months"], row["to_months"])
            if written == computed:
                continue
            reason = "years_mismatch"
            detail = (
                f"{reason} ({written[0]} to {written[1]} written, "
                f"{computed[0]} to {computed[1]} from reference_date {reference_date})"
            )
        report.drops.append(Drop("maturity_bucket", item.line, reason, detail))
        del buckets[key]


def _insert(con: duckdb.DuckDBPyConnection, table: str, rows: list[dict[str, Any]]) -> None:
    for start in range(0, len(rows), ROWS_PER_INSERT):
        chunk = rows[start : start + ROWS_PER_INSERT]
        columns = list(chunk[0])
        marks = ", ".join(["(" + ", ".join("?" * len(columns)) + ")"] * len(chunk))
        con.execute(
            f"INSERT INTO {table} ({', '.join(columns)}) VALUES {marks}",
            [row[column] for row in chunk for column in columns],
        )


def load(con: duckdb.DuckDBPyConnection, facts: Path) -> LoadReport:
    """Create the tables in an empty database and fill them from the <table>.jsonl files of a directory.

    A missing file is an empty table, except company.jsonl and document.jsonl when there is a fact file.
    Rows go in sorted by primary key, so the order of the lines in the input does not matter.
    """
    if not facts.is_dir():
        raise LoadError(f"{facts} is not a directory")
    present = {path.stem for path in facts.glob("*.jsonl")}
    if unknown := sorted(present - set(CONTRACTS)):
        raise LoadError(f"{facts} has files that match no table: {', '.join(f'{name}.jsonl' for name in unknown)}")
    if present & set(FACT_TABLES):
        for table in ("company", "document"):
            if table not in present:
                raise LoadError(f"{facts} has facts but no {table}.jsonl")

    # With compression, DuckDB writes what is in memory under a NULL of a numeric column, so 2 builds of the same
    # facts gave 2 different files. The file is committed and compared byte by byte, so it is stored uncompressed.
    con.execute("PRAGMA force_compression='uncompressed'")
    con.execute(SCHEMA.read_text(encoding="utf-8"))
    report = LoadReport()
    keys = {table: primary_key(con, table) for table in CONTRACTS}
    indexes = {
        table: _by_key(table, _read(facts / f"{table}.jsonl", table, report), keys[table], report)
        for table in CONTRACTS
    }

    links = foreign_keys(con)
    errors = [
        f"{_name(table, item, keys[table])}: {error}"
        for table, index in indexes.items()
        for item in index.values()
        for error in _link_errors(item, [link for link in links if link.table == table], indexes)
    ]
    if errors:
        more = [f"... and {len(errors) - ERRORS_SHOWN} more"] if len(errors) > ERRORS_SHOWN else []
        # A dropped parent is a common cause, so the drops are part of the message.
        dropped = [drop.describe() for drop in report.drops[:ERRORS_SHOWN]]
        raise LoadError("\n".join(errors[:ERRORS_SHOWN] + more + dropped))

    _drop_wrong_years(indexes, report)
    for table, index in indexes.items():
        _insert(con, table, [index[key].row for key in sorted(index)])
        report.loaded[table] = len(index)
    return report
