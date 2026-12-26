"""The page store of src/pages loads into the warehouse of src/warehouse. It reads the committed store, offline."""
import csv
import json

import duckdb

from src.pages.cache import PAGES_DIR, UNIVERSE_CSV
from src.pages.collect import company_pages
from src.warehouse.build import build
from src.warehouse.records import PageRecord
from tests.fixtures.pages.make import NOTES, package, pdf


def stored_lines():
    """Every line of the store as bytes, file by file."""
    return [line for path in sorted(PAGES_DIR.glob("*.jsonl")) for line in path.read_bytes().splitlines(keepends=True)]


def write(path, records):
    path.write_text("".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records), encoding="utf-8")


def test_every_stored_line_meets_the_page_contract():
    lines = stored_lines()
    assert lines
    for line in lines:
        record = PageRecord.model_validate_json(line)
        assert record.located_by and record.text


def test_a_newly_collected_page_meets_the_page_contract(tmp_path, monkeypatch):
    monkeypatch.setenv("ROUND1_CACHE", str(tmp_path / "cache"))
    company = {"cd_cvm": 1, "id_doc": "77", "version": 1, "received": "2026-03-01", "reference_date": "2025-12-31"}
    _, records = company_pages(company, package(tmp_path / "p.zip", [("412", "n.pdf", pdf(NOTES))]))
    assert records
    for record in records:
        assert PageRecord.model_validate_json(json.dumps(record)).id_doc == 77


def test_the_stored_pages_build_a_warehouse_with_no_drop_and_no_orphan(tmp_path):
    with open(UNIVERSE_CSV, encoding="utf-8", newline="") as handle:
        universe = list(csv.DictReader(handle))
    facts, out = tmp_path / "facts", tmp_path / "wh.duckdb"
    facts.mkdir()
    write(facts / "company.jsonl", [
        {"cd_cvm": int(row["cd_cvm"]), "name": row["name"], "cnpj": "".join(filter(str.isdigit, row["cnpj"]))}
        for row in universe
    ])
    write(facts / "document.jsonl", [
        {
            "id_doc": int(row["id_doc"]), "cd_cvm": int(row["cd_cvm"]), "version": int(row["version"]),
            "received": row["received"], "doc_type": "DFP", "reference_date": row["reference_date"],
        }
        for row in universe
    ])
    lines = stored_lines()
    (facts / "page.jsonl").write_bytes(b"".join(lines))

    report = build(facts, out, check=True)

    assert report.drops == []
    assert (report.loaded["company"], report.loaded["document"]) == (len(universe), len(universe))
    assert report.loaded["page"] == len(lines) > 0
    stored = [json.loads(line) for line in lines]
    with duckdb.connect(str(out), read_only=True) as con:
        rows = con.execute("SELECT id_doc, page, text_sha256, text_length FROM page").fetchall()
    assert sorted(rows) == sorted((r["id_doc"], r["page"], r["text_sha256"], len(r["text"])) for r in stored)
