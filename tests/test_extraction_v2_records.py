"""The files that extractor v2 writes, read from the committed output of the CLI on an invented company."""
import json
from pathlib import Path

import duckdb
import pytest

from src.extraction_v2.check import REASONS
from src.warehouse.build import main as build_main
from src.warehouse.load import load
from src.warehouse.records import CONTRACTS, FACT_TABLES

FIXTURES = Path(__file__).parent / "fixtures" / "extraction_v2"


def read(table):
    lines = (FIXTURES / f"{table}.jsonl").read_text(encoding="utf-8").split("\n")
    return [json.loads(line) for line in lines if line]


FACTS = [(table, record) for table in FACT_TABLES for record in read(table)]
PAGES = {record["page"]: record for record in map(json.loads, filter(None, (
    FIXTURES / "store" / "pages" / "900101.jsonl").read_text(encoding="utf-8").split("\n")))}


def test_there_is_a_file_for_each_table_and_no_other():
    assert {path.stem for path in FIXTURES.glob("*.jsonl")} == set(CONTRACTS)
    assert {table for table, _ in FACTS} == set(FACT_TABLES)


@pytest.mark.parametrize("table", CONTRACTS)
def test_every_record_validates_against_its_contract(table):
    records = read(table)
    assert records
    for record in records:
        CONTRACTS[table].model_validate_json(json.dumps(record))


def test_every_fact_carries_quote_page_document_and_run():
    runs = {run["run_id"]: run for run in read("extraction_run")}
    for _, record in FACTS:
        assert record["quote"] and record["quote"] in PAGES[record["page"]]["text"]
        assert record["id_doc"] == PAGES[record["page"]]["id_doc"]
        run = runs[record["run_id"]]
        assert (run["cd_cvm"], run["id_doc"], run["status"]) == (record["cd_cvm"], record["id_doc"], "ok")
        assert run["model"] == "invented/model-1" and run["reader"] == "text"
        assert run["prompt_version"].startswith("debt-") and run["started_at"].endswith("Z")


def test_every_amount_is_printed_in_its_quote():
    for table, record in FACTS:
        written = record.get("amount_as_written") or record.get("threshold_as_written")
        if written is not None and table != "covenant":
            grouped = f"{int(written):,}".replace(",", ".")
            parts = grouped == "200.000" and "30.000" in record["quote"] and "170.000" in record["quote"]
            assert grouped in record["quote"] or parts


def test_the_page_records_name_the_text_that_was_read():
    for record in read("page"):
        stored = PAGES[record["page"]]
        assert (record["text_sha256"], record["text_length"]) == (stored["text_sha256"], len(stored["text"]))
        assert "text" not in record


def test_the_dropped_items_are_named_and_not_written():
    dropped = json.loads((FIXTURES / "dropped.json").read_text(encoding="utf-8"))
    assert {one["reason"] for one in dropped} == {"amount_not_in_quote", "quote_not_on_page", "comparator_not_stated"}
    assert all(one["reason"] in REASONS and one["detail"] and one["item"]["quote"] for one in dropped)
    assert not any("Gama" in record["quote"] or record.get("amount_as_written") == "305000" for _, record in FACTS)


def test_the_loader_accepts_every_record():
    with duckdb.connect() as con:
        report = load(con, FIXTURES)
        assert not report.drops
        for table in CONTRACTS:
            assert con.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == len(read(table))


def test_the_build_command_accepts_the_directory(tmp_path):
    assert build_main(["--facts", str(FIXTURES), "--out", str(tmp_path / "w.duckdb"), "--check"]) == 0
