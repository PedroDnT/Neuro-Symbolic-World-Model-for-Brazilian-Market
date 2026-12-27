"""The facts of round 1 (store/final/facts) load into the linked store as they are."""
import csv
import re
from pathlib import Path

import duckdb
import pytest

from src.linked.load import WAREHOUSE_FACTS, load

STORE = Path(__file__).parents[1] / "store"
FACTS = STORE / "final" / "facts"
WAREHOUSE = STORE / "final" / "warehouse.duckdb"


@pytest.fixture(scope="module")
def loaded():
    with duckdb.connect() as con:
        report = load(con, [FACTS])
        con.execute(f"ATTACH '{WAREHOUSE}' AS old (READ_ONLY)")
        yield con, report


def test_every_fact_loads_with_the_same_counts(loaded):
    con, report = loaded
    assert report.refusals == [] and not report.repeated and not any(report.nulled.values())
    for table in ("company", "document", "page", *WAREHOUSE_FACTS):
        lines = len((FACTS / f"{table}.jsonl").read_bytes().splitlines())
        assert lines > 0
        assert report.read[table] == report.loaded[table] == lines
        assert con.execute(f"SELECT count(*) FROM {table}").fetchone() == (lines,)


@pytest.mark.parametrize("table", WAREHOUSE_FACTS)
def test_every_fact_keeps_its_fields_and_its_key(loaded, table):
    con, _ = loaded
    columns = [row[0] for row in con.execute(f"DESCRIBE old.{table}").fetchall()]
    kept = ", ".join(column for column in columns if column not in ("cd_cvm", "id_doc"))
    new = con.execute(
        f"SELECT cd_cvm, CAST(source_id AS INTEGER), {kept.replace('page', table + '.page')} FROM {table} "
        f"JOIN company ON cnpj = company_cnpj ORDER BY {table}_id"
    ).fetchall()
    assert new == con.execute(f"SELECT cd_cvm, id_doc, {kept} FROM old.{table} ORDER BY {table}_id").fetchall()


def test_the_companies_have_the_cnpj_of_the_universe(loaded):
    con, _ = loaded
    with (STORE / "universe_round1.csv").open(encoding="utf-8") as lines:
        universe = {(int(row["cd_cvm"]), re.sub(r"\D", "", row["cnpj"])) for row in csv.DictReader(lines)}
    assert set(con.execute("SELECT cd_cvm, cnpj FROM company").fetchall()) == universe
