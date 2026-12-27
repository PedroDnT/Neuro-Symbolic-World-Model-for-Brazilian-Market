"""The linked store on invented records: a trustee report, a rating report, CVM tables and a DFP fact in 1 store."""
import json
import re
import shutil
from decimal import Decimal
from pathlib import Path
from typing import get_args

import duckdb
import pytest

from src.linked.build import main
from src.linked.load import SCHEMA, load, upsert_sql
from src.linked.records import CONTRACTS, EVIDENCE, CovenantTestRecord, InstrumentRecord, Metric
from src.warehouse.load import LoadError
from src.warehouse.records import CovenantRecord

FIXTURES = Path(__file__).parent / "fixtures" / "linked"
NAMES = ("trustee", "rating", "cvm", "dfp")
INPUTS = [FIXTURES / name for name in NAMES]
ROWS = {
    "company": 2, "provider": 3, "document": 4, "page": 4, "instrument": 2, "company_control": 1, "service": 2,
    "covenant_test": 2, "rating_claim": 3, "audit_opinion": 1, "debt_line": 2, "maturity_bucket": 1, "covenant": 1,
}


@pytest.fixture
def inputs(tmp_path):
    """Copies of the fixture directories that a test can change."""
    return [Path(shutil.copytree(FIXTURES / name, tmp_path / name)) for name in NAMES]


def add(facts, table, base=0, **changes):
    """Append a copy of a fixture record with some fields changed."""
    path = facts / f"{table}.jsonl"
    records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    with path.open("a", encoding="utf-8") as out:
        out.write(json.dumps({**records[base], **changes}, ensure_ascii=False) + "\n")


def contents(con):
    return {table: con.execute(f"SELECT * FROM {table} ORDER BY ALL").fetchall() for table in CONTRACTS}


def run(inputs, out):
    return main(["--inputs", *map(str, inputs), "--out", str(out), "--check"])


# AC1: all sources in 1 store, and a second load changes nothing


def test_all_sources_load_into_one_store_and_a_second_load_changes_nothing():
    with duckdb.connect() as con:
        report = load(con, INPUTS)
        first = contents(con)
        assert {table: len(rows) for table, rows in first.items()} == report.loaded == ROWS
        assert report.refusals == []
        again = load(con, INPUTS)
        assert contents(con) == first and again.loaded == report.loaded


def test_the_command_gives_the_same_bytes_and_finds_no_orphan(tmp_path, capsys):
    outs = [tmp_path / "1.duckdb", tmp_path / "2.duckdb"]
    assert [run(INPUTS, out) for out in outs] == [0, 0]
    assert outs[0].read_bytes() == outs[1].read_bytes()
    assert capsys.readouterr().out.endswith("foreign key check: no orphan\n")


def test_a_covenant_joins_to_the_trustee_the_auditor_the_subsidiary_and_the_debt():
    with duckdb.connect() as con:
        load(con, INPUTS)
        found = con.execute("""
            SELECT c.name, c.cd_cvm, t.level, t.limit_value, trustee.name, auditor.name, child.name, d.amount_brl
            FROM covenant_test t
            JOIN instrument i USING (asset_code)
            JOIN company c ON c.cnpj = i.issuer_cnpj
            JOIN service s ON s.asset_code = i.asset_code JOIN provider trustee USING (provider_key)
            JOIN service a ON a.company_cnpj = c.cnpj JOIN provider auditor ON auditor.provider_key = a.provider_key
            JOIN company_control k ON k.parent_cnpj = c.cnpj JOIN company child ON child.cnpj = k.child_cnpj
            JOIN debt_line d ON d.company_cnpj = c.cnpj AND d.amount_brl IS NOT NULL
            WHERE t.state = 'read'""").fetchall()
    assert found == [(
        "Exemplo Energia S.A.", 99901, Decimal("1.87"), Decimal("3.5"), "Exemplo Agente Fiduciário Ltda.",
        "Exemplo Auditores Independentes", "Exemplo Geração Ltda.", Decimal(1234000),
    )]


# Records that meet


def test_an_entity_keeps_the_first_name_and_takes_the_missing_code():
    with duckdb.connect() as con:
        report = load(con, INPUTS)
        name, code = con.execute("SELECT name, cd_cvm FROM company WHERE cnpj = '11222333000181'").fetchone()
    assert (name, code) == ("Exemplo Energia S.A.", 99901)
    assert report.repeated["company"] == 3 and report.renamed["company"] == 2


def test_the_evidence_of_an_instrument_is_the_one_that_names_the_issuer(inputs):
    trustee, _, cvm, _ = inputs
    line = json.loads((trustee / "instrument.jsonl").read_text(encoding="utf-8").splitlines()[0])
    bare = {**line, "issuer_cnpj": None, "isin": None, "quote": "Ativo EXMP11"}
    (cvm / "instrument.jsonl").write_text(json.dumps(bare) + "\n", encoding="utf-8")
    with duckdb.connect() as con:
        load(con, [cvm, *(facts for facts in inputs if facts != cvm)])
        found = con.execute("SELECT issuer_cnpj, isin, quote FROM instrument WHERE asset_code = 'EXMP11'").fetchone()
    assert found == ("11222333000181", "BREXMPDBS001", "Código do Ativo: EXMP11")


def test_an_upsert_writes_a_changed_fact_over_the_old_one(inputs):
    path = inputs[0] / "covenant_test.jsonl"
    with duckdb.connect() as con:
        load(con, inputs)
        text = path.read_text(encoding="utf-8").replace('"level": 1.87', '"level": 1.88')
        path.write_text(text.replace('"reader_version": "1"', '"reader_version": "2"'), encoding="utf-8")
        load(con, inputs)
        found = con.execute("SELECT level, reader_version FROM covenant_test WHERE state = 'read'").fetchall()
    assert found == [(Decimal("1.88"), "2")]


@pytest.mark.parametrize("place, table, changes, message", [
    (0, "covenant_test", {"level": 9.9}, "contradicts"),
    (2, "company_control", {"stake_percent": "10"}, "contradicts"),
    (2, "company", {"cd_cvm": 5}, "contradicts"),
    (2, "company", {"cnpj": "66777888000181"}, "same cd_cvm"),
    (0, "covenant_test", {"asset_code": "NONE11"}, "instrument NONE11 is not in the store"),
    (0, "covenant_test", {"page": 99, "occurrence": 2}, "page cvm_ipe, 9000001, 1, 99 is not in the store"),
    (2, "service", {"provider_cnpj": None, "provider_name": "Outro Auditor"}, "provider name:Outro Auditor is not"),
])
def test_a_contradiction_or_a_missing_row_fails_and_leaves_the_old_file(
    inputs, tmp_path, capsys, place, table, changes, message
):
    out = tmp_path / "store.duckdb"
    out.write_text("old")
    add(inputs[place], table, **changes)
    assert run(inputs, out) == 1
    assert message in capsys.readouterr().err
    assert out.read_text() == "old"


def test_a_directory_with_an_unknown_file_or_a_warehouse_fact_alone_fails(inputs):
    (inputs[0] / "covenants.jsonl").write_text("{}\n")
    with duckdb.connect() as con, pytest.raises(LoadError, match="match no table: covenants.jsonl"):
        load(con, inputs)
    (inputs[0] / "covenants.jsonl").rename(inputs[0] / "debt_line.jsonl")
    with duckdb.connect() as con, pytest.raises(LoadError, match="only from a directory of src/warehouse"):
        load(con, inputs)


# The schema


def test_every_table_and_column_has_a_comment_and_a_named_unique_key():
    schema = SCHEMA.read_text(encoding="utf-8")
    with duckdb.connect() as con:
        con.execute(schema)
        tables = con.execute("SELECT table_name, comment FROM duckdb_tables()").fetchall()
        columns = con.execute(
            "SELECT table_name, column_name FROM duckdb_columns() WHERE NOT internal AND comment IS NULL"
        ).fetchall()
    assert {table for table, comment in tables if comment} == set(CONTRACTS)
    assert columns == []
    for table, contract in CONTRACTS.items():
        assert f"CONSTRAINT uq_{table} UNIQUE ({', '.join(contract.key)})" in schema


def test_the_lists_of_the_schema_are_the_lists_of_the_contracts():
    schema = SCHEMA.read_text(encoding="utf-8")
    checked = 0
    for table, contract in CONTRACTS.items():
        for name, info in contract.model_fields.items():
            values = [value for part in (info.annotation, *get_args(info.annotation)) for value in get_args(part)]
            values = [value for value in values if isinstance(value, str)]
            if values:
                found = re.search(rf"CONSTRAINT ck_{table}_{name}\s+CHECK \({name} IN \((.*?)\)\)", schema, re.S)
                assert re.findall(r"'(.*?)'", found[1]) == values, (table, name)
                checked += 1
    assert checked == 8
    assert get_args(Metric) == get_args(CovenantRecord.model_fields["metric"].annotation)


def test_a_record_that_a_writer_dumps_reads_back_equal():
    for table, contract in (("covenant_test", CovenantTestRecord), ("instrument", InstrumentRecord)):
        line = (FIXTURES / "trustee" / f"{table}.jsonl").read_text(encoding="utf-8").splitlines()[0]
        record = contract.model_validate(json.loads(line, parse_float=Decimal))
        assert contract.model_validate(json.loads(record.model_dump_json(), parse_float=Decimal)) == record


def test_the_upsert_takes_the_marks_of_another_driver():
    query = upsert_sql("company", ["cnpj", "name", "cd_cvm"], 2, mark="%s")
    assert query.startswith("INSERT INTO company (cnpj, name, cd_cvm) VALUES (%s, %s, %s), (%s, %s, %s) ON CONFLICT")
    assert set(EVIDENCE) >= {"source", "page", "quote", "row_key", "reader"}
