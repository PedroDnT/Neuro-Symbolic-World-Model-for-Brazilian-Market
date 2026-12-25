"""The schema as DuckDB stores it. Every check reads the DuckDB catalog, not the text of schema.sql."""
import re
from typing import Literal, get_args, get_origin

import duckdb
import pytest

from src.extraction.schemas import DebtSlice
from src.warehouse.load import SCHEMA, foreign_keys, primary_key
from src.warehouse.records import CONTRACTS, FACT_TABLES, FactRecord


@pytest.fixture(scope="module")
def con():
    with duckdb.connect() as con:
        con.execute(SCHEMA.read_text(encoding="utf-8"))
        yield con


def columns(con, table):
    return dict(
        con.execute(
            "SELECT column_name, is_nullable FROM duckdb_columns() WHERE table_name = ? ORDER BY column_index", [table]
        ).fetchall()
    )


def test_the_tables_are_the_contracts(con):
    stored = {name for (name,) in con.execute("SELECT table_name FROM duckdb_tables()").fetchall()}
    assert stored == set(CONTRACTS)
    assert set(FACT_TABLES) == {"debt_line", "maturity_bucket", "covenant"}


def test_every_table_has_a_primary_key_and_a_comment(con):
    for table, comment in con.execute("SELECT table_name, comment FROM duckdb_tables()").fetchall():
        assert primary_key(con, table)
        assert comment and comment.endswith("."), table


def test_every_column_has_a_comment_that_explains_its_null(con):
    rows = con.execute(
        "SELECT table_name, column_name, comment, is_nullable FROM duckdb_columns() WHERE NOT internal"
    ).fetchall()
    assert len(rows) > 60
    for table, column, comment, nullable in rows:
        assert comment and comment.endswith("."), (table, column)
        assert bool(re.search(r"\bnull\b", comment, re.IGNORECASE)) == nullable, (table, column)


def test_every_reference_is_a_declared_foreign_key(con):
    """A table that has all the key columns of another table refers to it, so it must declare the foreign key."""
    declared = {(link.table, link.columns, link.parent, link.parent_columns) for link in foreign_keys(con)}
    expected = set()
    for parent in CONTRACTS:
        key = primary_key(con, parent)
        for table in CONTRACTS:
            if table != parent and set(key) <= set(columns(con, table)):
                expected.add((table, key, parent, key))
    assert declared == expected
    for table in FACT_TABLES:
        assert {link[2] for link in declared if link[0] == table} == {"company", "document", "page", "extraction_run"}


def test_no_column_looks_like_an_undeclared_reference(con):
    linked = {(link.table, column) for link in foreign_keys(con) for column in link.columns}
    for table in CONTRACTS:
        for column in columns(con, table):
            if column.endswith("_id") or column.startswith("id_") or column == "cd_cvm":
                assert (table, column) in linked or column in primary_key(con, table), (table, column)


def closed_list(annotation):
    if get_origin(annotation) is Literal:
        return set(get_args(annotation))
    lists = [found for arg in get_args(annotation) if (found := closed_list(arg))]
    return lists[0] if lists else None


def test_closed_lists_are_the_same_in_the_database_the_contract_and_the_comment(con):
    seen = 0
    for table, contract in CONTRACTS.items():
        for name, info in contract.model_fields.items():
            allowed = closed_list(info.annotation)
            if allowed is None:
                continue
            seen += 1
            checks = con.execute(
                "SELECT expression FROM duckdb_constraints() "
                "WHERE constraint_type = 'CHECK' AND table_name = ? AND constraint_column_names = [?]",
                [table, name],
            ).fetchall()
            assert len(checks) == 1, (table, name)
            inside = re.search(r" IN \((.*?)\)", checks[0][0]).group(1)
            assert set(inside.replace("'", "").split(", ")) == {str(value) for value in allowed}, (table, name)
            comment = con.execute(
                "SELECT comment FROM duckdb_columns() WHERE table_name = ? AND column_name = ?", [table, name]
            ).fetchone()[0]
            assert all(str(value) in comment for value in allowed), (table, name)
    assert seen == 17


def test_the_indexers_are_those_of_the_extraction():
    indexer = CONTRACTS["debt_line"].model_fields["indexer"].annotation
    assert get_args(indexer) == get_args(DebtSlice.model_fields["indexer"].annotation)


def test_nullable_columns_are_the_optional_fields(con):
    for table, contract in CONTRACTS.items():
        for column, nullable in columns(con, table).items():
            if (table, column) == ("page", "text_length") or column == getattr(contract, "id_column", None):
                assert not nullable
                continue
            assert (type(None) in get_args(contract.model_fields[column].annotation)) == nullable, (table, column)


def test_every_fact_contract_carries_its_provenance():
    for table in FACT_TABLES:
        assert issubclass(CONTRACTS[table], FactRecord)
        for name in ("quote", "page", "id_doc", "cd_cvm", "run_id"):
            assert CONTRACTS[table].model_fields[name].is_required()


def test_amounts_are_decimal(con):
    types = con.execute(
        "SELECT DISTINCT data_type FROM duckdb_columns() WHERE NOT internal "
        "AND column_name <> 'amount_basis' AND (column_name LIKE 'amount%' "  # amount_basis is a closed list of text
        "OR column_name LIKE 'threshold%' OR column_name LIKE 'current_level%' OR column_name = 'cost_usd')"
    ).fetchall()
    assert types and all(name.startswith("DECIMAL") for (name,) in types)
