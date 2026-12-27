"""Load JSONL records of several directories into the linked store.

Each input directory holds <table>.jsonl files in the format of records.py, or is a directory of src/warehouse, such
as store/final/facts, which is known by its extraction_run.jsonl.

What happens to a record that is not new and right:
- It breaks its contract, or holds a CPF: refused, and counted with a reason.
- It has a bad CNPJ in a field that is only a link: the field becomes null, and that is counted.
- It repeats the key of a record before it, with the same content: counted as repeated. An entity takes from it the
  values that it did not have; the name and the evidence of the first record stay. The evidence of an instrument is
  the one of the record that names the issuer.
- It contradicts a record with the same key, or points to a record that is not there: the whole load fails (LoadError),
  because the fault can be in the other record and a silent drop would hide it.
"""
from __future__ import annotations

import json
from collections import Counter
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterator, NamedTuple

import duckdb
from pydantic import ValidationError

from src.linked.records import CONTRACTS, EVIDENCE, WAREHOUSE_FACTS
from src.warehouse.load import LoadError, foreign_keys
from src.warehouse.load import load as load_warehouse

SCHEMA = Path(__file__).with_name("schema.sql")
ENTITIES = ("company", "provider", "document", "instrument")
# CVM numbers a filing (DFP, ITR, FRE) in its document system: the id_doc of src/warehouse.
CVM_SOURCE = "cvm_enet"
ROWS_PER_UPSERT = 500
ERRORS_SHOWN = 20

WAREHOUSE_ENTITIES = {
    "company": "SELECT cnpj, name, cd_cvm FROM company ORDER BY cd_cvm",
    "document": f"""
        SELECT '{CVM_SOURCE}' AS source, CAST(id_doc AS VARCHAR) AS source_id, version,
               coalesce(doc_type, 'not recorded') AS doc_type, cnpj AS company_cnpj, reference_date, received
        FROM document JOIN company USING (cd_cvm) ORDER BY id_doc""",
    "page": f"""
        SELECT '{CVM_SOURCE}' AS source, CAST(id_doc AS VARCHAR) AS source_id, version, page, text_sha256, text_length
        FROM page JOIN document USING (id_doc) ORDER BY id_doc, page""",
}
WAREHOUSE_FACT = f"""
    SELECT fact.* EXCLUDE (cd_cvm, id_doc), cnpj AS company_cnpj, '{CVM_SOURCE}' AS source,
           CAST(fact.id_doc AS VARCHAR) AS source_id, version, model || '/' || reader AS reader,
           prompt_version AS reader_version
    FROM {{table}} fact
    JOIN company ON company.cd_cvm = fact.cd_cvm
    JOIN document ON document.id_doc = fact.id_doc
    JOIN extraction_run run ON run.run_id = fact.run_id
    ORDER BY {{table}}_id"""


class Refusal(NamedTuple):
    table: str
    where: str
    reason: str  # the first fault, as "field: kind"


@dataclass
class LoadReport:
    read: Counter[str] = field(default_factory=Counter)  # read = loaded + repeated + refused, for each table
    loaded: dict[str, int] = field(default_factory=dict)
    repeated: Counter[str] = field(default_factory=Counter)
    refusals: list[Refusal] = field(default_factory=list)
    nulled: dict[str, Counter[str]] = field(default_factory=dict)  # table -> "field: reason" -> count
    renamed: Counter[str] = field(default_factory=Counter)  # records with another name for the same key

    def refused(self, table: str) -> Counter[str]:
        return Counter(refusal.reason for refusal in self.refusals if refusal.table == table)

    def __str__(self) -> str:
        lines = []
        for table, loaded in self.loaded.items():
            refused = self.refused(table)
            lines.append(
                f"{table}: {self.read[table]} read, {loaded} loaded, {self.repeated[table]} repeated, "
                f"{refused.total()} refused"
            )
            lines += [f"  refused {count} x {reason}" for reason, count in sorted(refused.items())]
            lines += [f"  set to null {count} x {why}" for why, count in sorted(self.nulled.get(table, {}).items())]
            if self.renamed[table]:
                lines.append(f"  first name kept {self.renamed[table]} x")
        return "\n".join(lines)


class _Item(NamedTuple):
    where: str
    row: dict[str, Any]


def _from_warehouse(facts: Path, report: LoadReport) -> Iterator[tuple[str, str, dict[str, Any]]]:
    """The records of a src/warehouse directory in the format of records.py. The warehouse loader checks them first."""
    with duckdb.connect() as con:
        checked = load_warehouse(con, facts)
        for drop in checked.drops:
            if drop.table in CONTRACTS:
                report.read[drop.table] += 1
                report.refusals.append(Refusal(drop.table, f"{facts / drop.table}.jsonl line {drop.line}", drop.reason))
        queries = WAREHOUSE_ENTITIES | {table: WAREHOUSE_FACT.format(table=table) for table in WAREHOUSE_FACTS}
        for table, query in queries.items():
            found = con.execute(query)
            columns = [column[0] for column in found.description]
            for number, values in enumerate(found.fetchall(), start=1):
                yield table, f"{facts} {table} {number}", dict(zip(columns, values))


def _from_jsonl(facts: Path, report: LoadReport) -> Iterator[tuple[str, str, Any]]:
    for table in CONTRACTS:
        path = facts / f"{table}.jsonl"
        if not path.exists():
            continue
        if table in WAREHOUSE_FACTS:
            raise LoadError(f"{path}: this table is read only from a directory of src/warehouse (extraction_run.jsonl)")
        # Bytes, so that a line ends only at a newline and not at another Unicode line separator inside a quote.
        with path.open("rb") as lines:
            for number, line in enumerate(lines, start=1):
                if not line.strip():
                    continue
                where = f"{path} line {number}"
                try:
                    yield table, where, json.loads(line, parse_float=Decimal)
                except ValueError:
                    report.read[table] += 1
                    report.refusals.append(Refusal(table, where, "invalid_json"))


def _records(facts: Path, report: LoadReport) -> Iterator[tuple[str, str, Any]]:
    if not facts.is_dir():
        raise LoadError(f"{facts} is not a directory")
    present = {path.stem for path in facts.glob("*.jsonl")}
    if not present:
        raise LoadError(f"{facts} has no .jsonl file")
    if "extraction_run" in present:
        return _from_warehouse(facts, report)
    if unknown := sorted(present - set(CONTRACTS)):
        raise LoadError(f"{facts} has files that match no table: {', '.join(f'{name}.jsonl' for name in unknown)}")
    return _from_jsonl(facts, report)


def _merge(table: str, first: _Item, second: _Item, report: LoadReport) -> _Item:
    """1 record from 2 with the same key."""
    report.repeated[table] += 1
    if table == "instrument" and first.row["issuer_cnpj"] is None and second.row["issuer_cnpj"] is not None:
        first, second = second, first
    row = dict(first.row)
    for column, value in second.row.items():
        if column in EVIDENCE and column not in CONTRACTS[table].key or value == row[column]:
            continue
        if table in ENTITIES and value is None:
            continue
        if table in ENTITIES and row[column] is None:
            row[column] = value
        elif column == "name":
            report.renamed[table] += 1
        else:
            raise LoadError(f"{table}: {second.where} contradicts {first.where}, which has the same key, in {column}")
    return _Item(first.where, row)


def _link_errors(rows: dict[str, dict[tuple, _Item]], con: duckdb.DuckDBPyConnection) -> list[str]:
    """The rows that point to a missing row, and the rows that break a UNIQUE constraint other than the key."""
    errors = []
    for link in foreign_keys(con):
        parents = {tuple(item.row[column] for column in link.parent_columns) for item in rows[link.parent].values()}
        for item in rows[link.table].values():
            key = tuple(item.row[column] for column in link.columns)
            if None not in key and key not in parents:
                target = ", ".join(map(str, key))
                errors.append(f"{link.table}: {item.where}: {link.parent} {target} is not in the store")
    codes: dict[int, _Item] = {}
    for item in rows["company"].values():
        code = item.row["cd_cvm"]
        if code is not None and (first := codes.setdefault(code, item)) is not item:
            errors.append(f"company: {item.where} and {first.where} have the same cd_cvm {code} and another cnpj")
    return errors


def prepare(inputs: list[Path]) -> tuple[dict[str, list[dict[str, Any]]], LoadReport]:
    """The checked rows of each table, parents first and sorted by key, with the report. It writes to no store."""
    report = LoadReport()
    rows: dict[str, dict[tuple, _Item]] = {table: {} for table in CONTRACTS}
    for facts in inputs:
        for table, where, raw in _records(facts, report):
            report.read[table] += 1
            nulled: list[str] = []
            try:
                row = CONTRACTS[table].model_validate(raw, context=nulled).row()
            except ValidationError as error:
                fault = error.errors()[0]
                reason = ": ".join([*(str(part) for part in fault["loc"]), fault["type"]])
                report.refusals.append(Refusal(table, where, reason))
                continue
            report.nulled.setdefault(table, Counter()).update(nulled)
            item = _Item(where, row)
            key = tuple(row[column] for column in CONTRACTS[table].key)
            first = rows[table].get(key)
            rows[table][key] = item if first is None else _merge(table, first, item, report)

    with duckdb.connect() as con:
        con.execute(SCHEMA.read_text(encoding="utf-8"))
        errors = _link_errors(rows, con)
    if errors:
        more = [f"... and {len(errors) - ERRORS_SHOWN} more"] if len(errors) > ERRORS_SHOWN else []
        # A refused parent is a common cause, so the refusals are part of the message.
        refused = [f"refused {table}: {where}: {reason}" for table, where, reason in report.refusals[:ERRORS_SHOWN]]
        raise LoadError("\n".join(errors[:ERRORS_SHOWN] + more + refused))
    return {table: [index[key].row for key in sorted(index)] for table, index in rows.items()}, report


def upsert_sql(table: str, columns: list[str], rows: int, mark: str = "?") -> str:
    """The upsert of a number of rows, for DuckDB and for Postgres. A row that is already there is not written again.

    A null does not erase a value of an entity. DuckDB cannot update a row that another table points to, so there a
    changed entity needs a new build; Postgres has no such limit.
    """
    key = CONTRACTS[table].key
    kept = [column for column in columns if column not in key]
    new = {
        column: f"coalesce(excluded.{column}, {table}.{column})"
        if table in ENTITIES and column not in EVIDENCE
        else f"excluded.{column}"
        for column in kept
    }
    marks = ", ".join(["(" + ", ".join([mark] * len(columns)) + ")"] * rows)
    return (
        f"INSERT INTO {table} ({', '.join(columns)}) VALUES {marks} ON CONFLICT ({', '.join(key)}) DO UPDATE SET "
        + ", ".join(f"{column} = {value}" for column, value in new.items())
        + " WHERE "
        + " OR ".join(f"{table}.{column} IS DISTINCT FROM {value}" for column, value in new.items())
    )


def load(con: duckdb.DuckDBPyConnection, inputs: list[Path]) -> LoadReport:
    """Create the tables that are missing, and upsert the records of the input directories."""
    rows, report = prepare(inputs)
    # With compression, 2 builds of the same rows can give 2 different files: see src/warehouse/load.py.
    con.execute("PRAGMA force_compression='uncompressed'")
    # With several threads, DuckDB writes the rows of an upsert in an order that changes from build to build.
    con.execute("SET threads = 1")
    con.execute(SCHEMA.read_text(encoding="utf-8"))
    for table, records in rows.items():
        for start in range(0, len(records), ROWS_PER_UPSERT):
            chunk = records[start : start + ROWS_PER_UPSERT]
            columns = list(chunk[0])
            con.execute(upsert_sql(table, columns, len(chunk)), [row[column] for row in chunk for column in columns])
        report.loaded[table] = len(records)
    return report
