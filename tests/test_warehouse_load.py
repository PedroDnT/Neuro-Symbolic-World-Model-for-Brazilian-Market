"""The loader and the build command, on the invented records of tests/fixtures/warehouse."""
import hashlib
import json
import shutil
from datetime import datetime
from decimal import Decimal
from pathlib import Path

import duckdb
import pytest

from src.warehouse import build as build_module
from src.warehouse.build import build, check_links, count_orphans, main
from src.warehouse.load import ForeignKey, LoadError, load, primary_key
from src.warehouse.records import CONTRACTS, FACT_TABLES, DebtLineRecord

FIXTURES = Path(__file__).parent / "fixtures" / "warehouse"
# The facts of a real run: many numeric columns with NULL, which the small fixtures do not have.
ROUND_1 = Path(__file__).parents[1] / "store" / "benchmark" / "text-T3"


@pytest.fixture
def facts(tmp_path):
    """A copy of the fixture files that a test can change."""
    return Path(shutil.copytree(FIXTURES, tmp_path / "facts"))


def read(facts, table):
    lines = (facts / f"{table}.jsonl").read_text(encoding="utf-8").split("\n")
    return [json.loads(line) for line in lines if line]


def write(facts, table, records):
    text = "".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records)
    (facts / f"{table}.jsonl").write_text(text, encoding="utf-8")


def add(facts, table, base=0, **changes):
    """Append a copy of a fixture record with some fields changed. A change to `...` removes the field."""
    records = read(facts, table)
    record = {**records[base], **changes}
    write(facts, table, [*records, {name: value for name, value in record.items() if value is not ...}])


def tables(con):
    """Every table as text, sorted by primary key."""
    return {
        table: repr(con.execute(f"SELECT * FROM {table} ORDER BY {', '.join(primary_key(con, table))}").fetchall())
        for table in CONTRACTS
    }


def contents(path):
    with duckdb.connect(str(path), read_only=True) as con:
        return tables(con)


@pytest.fixture(scope="module")
def clean():
    """The tables of the fixture files as they are."""
    with duckdb.connect() as con:
        load(con, FIXTURES)
        return tables(con)


def query(path, sql):
    with duckdb.connect(str(path), read_only=True) as con:
        return con.execute(sql).fetchall()


# AC2: the same input gives the same content


def test_two_builds_of_real_facts_give_the_same_bytes(tmp_path):
    first, second = tmp_path / "a" / "1.duckdb", tmp_path / "b" / "2.duckdb"
    for path in (first, second):
        path.parent.mkdir()
        build(ROUND_1, path)
    assert hashlib.sha256(first.read_bytes()).hexdigest() == hashlib.sha256(second.read_bytes()).hexdigest()


def test_two_builds_give_the_same_content(tmp_path):
    first, second = tmp_path / "1.duckdb", tmp_path / "2.duckdb"
    report = build(FIXTURES, first)
    build(FIXTURES, second)
    assert contents(first) == contents(second)
    assert report.drops == []
    assert report.loaded == {table: len(read(FIXTURES, table)) for table in CONTRACTS}


def test_the_order_of_the_input_lines_does_not_matter(tmp_path, facts):
    for table in CONTRACTS:
        write(facts, table, read(facts, table)[::-1])
    build(FIXTURES, tmp_path / "1.duckdb")
    build(facts, tmp_path / "2.duckdb")
    assert contents(tmp_path / "1.duckdb") == contents(tmp_path / "2.duckdb")
    # Also without ORDER BY: rows are stored in key order.
    stored = query(tmp_path / "2.duckdb", "SELECT debt_line_id FROM debt_line")
    assert stored == sorted(stored)


def test_a_second_build_replaces_the_file(tmp_path, facts):
    out = tmp_path / "wh.duckdb"
    build(facts, out)
    write(facts, "covenant", [])
    build(facts, out)
    assert query(out, "SELECT count(*) FROM covenant") == [(0,)]


# AC3: a record that breaks its contract is dropped and counted

BAD = [
    ("debt_line", {"quote": ...}, "quote: missing"),
    ("debt_line", {"quote": None}, "quote: string_type"),
    ("debt_line", {"quote": "  "}, "quote: blank_text"),
    ("debt_line", {"page": ...}, "page: missing"),
    ("debt_line", {"page": 0}, "page: greater_than_equal"),
    ("debt_line", {"page": "41"}, "page: int_type"),
    ("debt_line", {"id_doc": ...}, "id_doc: missing"),
    ("debt_line", {"id_doc": None}, "id_doc: int_type"),
    ("debt_line", {"run_id": ...}, "run_id: missing"),
    ("debt_line", {"indexer": "LIBOR"}, "indexer: literal_error"),
    ("debt_line", {"amount_brl": -1234567000, "amount_as_written": -1234567}, "amount_brl: greater_than_equal"),
    ("debt_line", {"amount_as_written": "1.234.567"}, "amount_as_written: not_exact_number"),
    ("debt_line", {"amount_brl": True}, "amount_brl: not_exact_number"),
    ("debt_line", {"amount_brl": 1234567000.01}, "amount_mismatch"),
    ("debt_line", {"unit_factor": 1000000}, "amount_mismatch"),
    ("debt_line", {"unit_factor": 100}, "unit_factor: literal_error"),
    ("debt_line", {"unit_factor": True, "amount_brl": 1234567}, "unit_factor: not_whole_number"),
    ("debt_line", {"amount_brl": None}, "amount_incomplete"),
    ("debt_line", {"unit_basis": None}, "amount_incomplete"),
    ("debt_line", {"lender": ...}, "lender: missing"),
    ("debt_line", {"lender": ""}, "lender: blank_text"),
    ("debt_line", {"swapped_to_cdi": "no"}, "swapped_to_cdi: bool_type"),
    ("debt_line", {"currency": "USD"}, "currency_mismatch"),
    ("debt_line", {"debt_line_id": "mine"}, "debt_line_id: extra_forbidden"),
    ("maturity_bucket", {"quote": ...}, "quote: missing"),
    ("maturity_bucket", {"last_year": 2020}, "years_reversed"),
    ("maturity_bucket", {"amount_brl": None}, "amount_brl: not_exact_number"),
    ("maturity_bucket", {"amount_brl": 300000}, "amount_mismatch"),
    ("maturity_bucket", {"amount_basis": ...}, "amount_basis: missing"),
    ("maturity_bucket", {"amount_basis": None}, "amount_basis: literal_error"),
    ("maturity_bucket", {"amount_basis": "nominal"}, "amount_basis: literal_error"),
    ("maturity_bucket", {"includes_leases": ...}, "includes_leases: missing"),
    ("maturity_bucket", {"includes_leases": None}, "includes_leases: bool_type"),
    ("maturity_bucket", {"includes_leases": "no"}, "includes_leases: bool_type"),
    ("covenant", {"quote": ...}, "quote: missing"),
    ("covenant", {"comparator": "="}, "comparator: literal_error"),
    ("covenant", {"metric": "leverage"}, "metric: literal_error"),
    ("covenant", {"threshold": None}, "threshold: not_exact_number"),
    ("covenant", {"threshold": 3.1234567}, "threshold: decimal_max_places"),
    ("covenant", {"current_level": ...}, "current_level: missing"),
    ("extraction_run", {"run_id": "r", "started_at": "2026-01-05T12:00:00"}, "started_at: not_utc_time"),
    ("extraction_run", {"run_id": "r", "started_at": "2026-13-05T12:00:00Z"}, "started_at: value_error"),
    ("extraction_run", {"run_id": "r", "id_doc": None}, "document_status_mismatch"),
    ("extraction_run", {"run_id": "r", "reader": "ocr"}, "reader: literal_error"),
    ("page", {"page": 99, "text": "another text"}, "hash_mismatch"),
    ("page", {"page": 99, "text": ...}, "no_text_length"),
    ("page", {"page": 99, "text_length": 3}, "length_mismatch"),
    ("document", {"id_doc": 5, "received": "20/03/2025"}, "received: not_iso_date"),
    ("company", {"cd_cvm": 5, "cnpj": "123"}, "cnpj: string_pattern_mismatch"),
]


def check_drop(clean, facts, table, reason, changes, base=0):
    """Add 1 bad record: it is dropped with this reason, and the tables stay those of the fixture files."""
    line = len(read(facts, table)) + 1
    add(facts, table, base, **changes)
    with duckdb.connect() as con:
        report = load(con, facts)
        after = tables(con)
    assert report.dropped(table) == {reason: 1}
    assert [(drop.table, drop.line) for drop in report.drops] == [(table, line)]
    assert after == clean


@pytest.mark.parametrize("table, changes, reason", BAD, ids=[f"{table}-{reason}" for table, _, reason in BAD])
def test_a_bad_record_is_dropped_and_counted_and_the_rest_is_unchanged(clean, facts, table, changes, reason):
    check_drop(clean, facts, table, reason, changes)


def test_lines_that_are_not_records_are_counted(tmp_path, facts):
    with (facts / "covenant.jsonl").open("ab") as out:
        out.write(b'{"cd_cvm": 1\n\n[1]\n{"quote": "\xff"}\n')
    report = build(facts, tmp_path / "wh.duckdb")
    assert report.dropped("covenant") == {"invalid_json": 2, "model_type": 1}
    assert report.loaded["covenant"] == len(read(FIXTURES, "covenant"))


def test_a_lone_surrogate_is_dropped_and_not_a_crash(tmp_path, facts):
    line = json.dumps({**read(facts, "debt_line")[0], "quote": "abc \ud800"})
    with (facts / "debt_line.jsonl").open("a", encoding="utf-8") as out:
        out.write(line + "\n")
    report = build(facts, tmp_path / "wh.duckdb")
    assert report.dropped("debt_line") == {"quote: lone_surrogate": 1}


def test_a_record_with_two_faults_counts_once_and_names_both(tmp_path, facts):
    add(facts, "debt_line", quote=..., indexer="LIBOR")
    report = build(facts, tmp_path / "wh.duckdb")
    assert report.dropped("debt_line").total() == 1
    assert "quote: missing" in report.drops[0].detail and "indexer: literal_error" in report.drops[0].detail


def test_a_covenant_with_no_printed_direction_is_stored_as_not_stated(tmp_path, facts):
    add(facts, "covenant", comparator="not_stated")
    assert build(facts, tmp_path / "wh.duckdb").drops == []
    assert query(tmp_path / "wh.duckdb", "SELECT count(*) FROM covenant WHERE comparator = 'not_stated'") == [(1,)]


# AC7: covenant limits in reais

EQUITY = 3  # the position of the fixture covenant with a limit and a level in reais


def test_limits_in_reais_are_stored_with_amount_as_written_factor_and_basis(tmp_path):
    build(FIXTURES, tmp_path / "wh.duckdb")
    rows = query(
        tmp_path / "wh.duckdb",
        "SELECT metric, threshold, threshold_as_written, current_level, current_level_as_written, unit_factor, "
        "unit_basis FROM covenant WHERE level_unit = 'reais' ORDER BY threshold",
    )
    assert rows == [
        ("equity", Decimal(50_000_000), Decimal(50), Decimal(812_500_000), Decimal("812.5"), 1_000_000, "stated"),
        ("cash", Decimal(1_500_000_000), Decimal("1.5"), None, None, 1_000_000_000, "stated"),
    ]


def test_a_ratio_or_percent_limit_has_no_unit_factor(tmp_path):
    build(FIXTURES, tmp_path / "wh.duckdb")
    rows = query(
        tmp_path / "wh.duckdb",
        "SELECT DISTINCT level_unit, threshold_as_written, current_level_as_written, unit_factor, unit_basis "
        "FROM covenant WHERE level_unit <> 'reais' ORDER BY 1",
    )
    assert rows == [("percent", None, None, None, None), ("times", None, None, None, None)]


@pytest.mark.parametrize(
    "base, changes, reason",
    [
        (EQUITY, {"threshold": 50_000_000.01}, "amount_mismatch"),
        (EQUITY, {"threshold": 50}, "amount_mismatch"),
        (EQUITY, {"unit_factor": 1000}, "amount_mismatch"),
        (EQUITY, {"unit_factor": 100}, "unit_factor: literal_error"),
        (EQUITY, {"current_level": 812_500}, "current_level_mismatch"),
        (EQUITY, {"current_level_as_written": None}, "current_level_incomplete"),
        (EQUITY, {"current_level": None}, "current_level_incomplete"),
        (EQUITY, {"threshold_as_written": None}, "amount_incomplete"),
        (EQUITY, {"unit_factor": None}, "amount_incomplete"),
        (EQUITY, {"unit_basis": None}, "amount_incomplete"),
        (EQUITY, {"unit_basis": ...}, "unit_basis: missing"),
        (EQUITY, {"threshold": -50_000_000, "threshold_as_written": -50}, "threshold_as_written: greater_than_equal"),
        (EQUITY, {"threshold": 10**12, "threshold_as_written": 10**6}, "threshold: decimal_whole_digits"),
        (EQUITY, {"level_unit": "times"}, "amount_not_in_reais"),
        (EQUITY, {"level_unit": "BRL"}, "level_unit: literal_error"),
        (EQUITY, {"metric": "net_debt_to_ebitda"}, "unit_mismatch"),
        (0, {"metric": "equity"}, "unit_mismatch"),
        (0, {"unit_factor": 1}, "amount_not_in_reais"),
        (0, {"unit_basis": "stated"}, "amount_not_in_reais"),
        (0, {"threshold_as_written": 3.5}, "amount_not_in_reais"),
        (0, {"current_level_as_written": -0.2}, "amount_not_in_reais"),
        (0, {"level_unit": "reais", "metric": "other"}, "amount_incomplete"),
    ],
)
def test_a_bad_limit_is_dropped_and_counted_and_the_rest_is_unchanged(clean, facts, base, changes, reason):
    check_drop(clean, facts, "covenant", reason, changes, base)


def test_large_and_negative_levels_in_reais_are_exact(tmp_path, facts):
    # A limit of R$ 100 bn, and the largest that fits; equity can be negative.
    add(facts, "covenant", EQUITY, threshold=10**11, threshold_as_written=100, unit_factor=10**9,
        current_level="-123456789012.345678", current_level_as_written="-123.456789")
    add(facts, "covenant", EQUITY, threshold=10**11, threshold_as_written=100, unit_factor=10**9,
        current_level=-123456789000, current_level_as_written="-123.456789")
    add(facts, "covenant", EQUITY, metric="other", threshold="999999999999.999999",
        threshold_as_written="999999999999.999999", unit_factor=1, current_level=None, current_level_as_written=None)
    report = build(facts, tmp_path / "wh.duckdb")
    assert report.dropped("covenant") == {"current_level_mismatch": 1}
    rows = query(tmp_path / "wh.duckdb", "SELECT threshold, current_level FROM covenant WHERE threshold > 2e9 ORDER BY 1")
    assert rows == [
        (Decimal(10**11), Decimal(-123456789000)),
        (Decimal("999999999999.999999"), None),
    ]


@pytest.mark.parametrize("table", ["debt_line", "maturity_bucket"])
def test_an_amount_in_billions_loads(tmp_path, facts, table):
    add(facts, table, amount_brl=2_750_000_000, amount_as_written=2.75, unit_factor=10**9)
    assert build(facts, tmp_path / "wh.duckdb").drops == []
    rows = query(tmp_path / "wh.duckdb", f"SELECT amount_brl FROM {table} WHERE unit_factor = 1000000000")
    assert rows == [(Decimal(2_750_000_000),)]


@pytest.mark.parametrize(
    "change",
    [
        "threshold = threshold + 1", "current_level = 1", "unit_factor = NULL", "current_level_as_written = NULL",
        "level_unit = 'times'", "metric = 'current_ratio'", "threshold_as_written = NULL",
    ],
)
def test_the_table_itself_refuses_an_inconsistent_limit(change):
    with duckdb.connect() as con:
        load(con, FIXTURES)
        with pytest.raises(duckdb.ConstraintException, match="CHECK"):
            con.execute(f"UPDATE covenant SET {change} WHERE metric = 'equity'")


# AC4: a valid record that points to nothing fails the load


@pytest.mark.parametrize(
    "changes, missing",
    [
        ({"cd_cvm": 999999}, "company cd_cvm=999999 is not in the store"),
        ({"id_doc": 8888}, "document id_doc=8888 is not in the store"),
        ({"page": 77}, "page id_doc=9000012, page=77 is not in the store"),
        ({"run_id": "ghost"}, "extraction_run run_id=ghost is not in the store"),
        ({"cd_cvm": 900002}, "cd_cvm=900002 but document id_doc=9000012 has cd_cvm=900001"),
        ({"run_id": "run-alfa-v1"}, "id_doc=9000012 but extraction_run run_id=run-alfa-v1 has id_doc=9000011"),
    ],
)
@pytest.mark.parametrize("table", FACT_TABLES)
def test_an_orphan_fails_the_load_and_is_named(tmp_path, facts, table, changes, missing):
    line = len(read(facts, table)) + 1
    add(facts, table, **changes)
    out = tmp_path / "out" / "wh.duckdb"
    with pytest.raises(LoadError) as error:
        build(facts, out)
    assert missing in str(error.value)
    assert f"{table}.jsonl line {line} ({table}_id=" in str(error.value)
    assert list(out.parent.iterdir()) == []


def test_a_page_that_disagrees_with_its_document_fails(tmp_path, facts):
    add(facts, "page", page=99, version=1)
    with pytest.raises(LoadError, match="version=1 but document id_doc=9000012 has version=2"):
        build(facts, tmp_path / "wh.duckdb")


def test_the_facts_of_a_dropped_document_fail_and_the_drop_is_shown(tmp_path, facts):
    documents = read(facts, "document")
    documents[1]["received"] = "2025"
    write(facts, "document", documents)
    with pytest.raises(LoadError) as error:
        build(facts, tmp_path / "wh.duckdb")
    assert "document id_doc=9000012 is not in the store" in str(error.value)
    assert "dropped document.jsonl line 2: received: not_iso_date" in str(error.value)


def test_a_failed_load_keeps_the_old_file(tmp_path, facts):
    out = tmp_path / "out" / "wh.duckdb"
    build(facts, out)
    before = out.read_bytes()
    add(facts, "debt_line", id_doc=8888)
    with pytest.raises(LoadError):
        build(facts, out)
    assert out.read_bytes() == before
    assert list(out.parent.iterdir()) == [out]


@pytest.mark.parametrize("table", ["company", "document"])
def test_facts_need_the_company_and_document_files(tmp_path, facts, table):
    (facts / f"{table}.jsonl").unlink()
    with pytest.raises(LoadError, match=f"no {table}.jsonl"):
        build(facts, tmp_path / "wh.duckdb")


def test_a_missing_fact_file_is_an_empty_table(tmp_path, facts):
    (facts / "covenant.jsonl").unlink()
    assert build(facts, tmp_path / "wh.duckdb").loaded["covenant"] == 0


def test_a_file_that_matches_no_table_fails(tmp_path, facts):
    (facts / "covenant.jsonl").rename(facts / "covenants.jsonl")
    with pytest.raises(LoadError, match="covenants.jsonl"):
        build(facts, tmp_path / "wh.duckdb")


# Keys and equal records


def test_a_repeated_record_is_dropped_and_counted_not_merged_in_silence(tmp_path, facts):
    add(facts, "debt_line")
    add(facts, "company")
    report = build(facts, tmp_path / "wh.duckdb")
    assert report.dropped("debt_line") == {"duplicate_record": 1}
    assert report.dropped("company") == {"duplicate_record": 1}
    assert "duplicate_record of line 1" in str(report)
    assert report.loaded["debt_line"] == 8


def test_two_equal_lines_that_the_page_prints_are_both_kept(tmp_path):
    build(FIXTURES, tmp_path / "wh.duckdb")
    rows = query(
        tmp_path / "wh.duckdb",
        "SELECT occurrence, debt_line_id FROM debt_line WHERE instrument = 'Capital de giro' ORDER BY 1",
    )
    assert [occurrence for occurrence, _ in rows] == [1, 2]
    assert rows[0][1] != rows[1][1]


def test_two_different_records_with_one_key_fail(tmp_path, facts):
    add(facts, "company", name="Outro Nome Inventado S.A.")
    with pytest.raises(LoadError, match=r"company.jsonl line 4 \(cd_cvm=900001\) contradicts line 1"):
        build(facts, tmp_path / "wh.duckdb")


def test_the_key_depends_on_content_and_source_and_not_on_number_format():
    fields = read(FIXTURES, "debt_line")[0]
    key = DebtLineRecord(**fields).key()
    # A fixed value: a change of the key recipe changes every stored key, so it must be on purpose.
    assert key == "08a0af2a7753a1e8d94fc7f2fd96f025"
    assert DebtLineRecord(**{**fields, "amount_brl": "1234567000.00"}).key() == key
    for change in ({"page": 42}, {"run_id": "other"}, {"quote": fields["quote"] + " "}, {"occurrence": 2}):
        assert DebtLineRecord(**{**fields, **change}).key() != key


def test_a_record_written_by_pydantic_loads_the_same(tmp_path, facts):
    for table, contract in CONTRACTS.items():
        with (facts / f"{table}.jsonl").open("rb") as lines:
            records = [contract.model_validate(json.loads(line, parse_float=Decimal)) for line in lines]
        (facts / f"{table}.jsonl").write_text(
            "".join(record.model_dump_json() + "\n" for record in records), encoding="utf-8"
        )
    build(FIXTURES, tmp_path / "1.duckdb")
    assert build(facts, tmp_path / "2.duckdb").drops == []
    assert contents(tmp_path / "1.duckdb") == contents(tmp_path / "2.duckdb")


# Values arrive unchanged


def test_null_and_zero_stay_different(tmp_path):
    build(FIXTURES, tmp_path / "wh.duckdb")
    rows = query(
        tmp_path / "wh.duckdb",
        "SELECT instrument, amount_brl, unit_factor FROM debt_line "
        "WHERE amount_brl IS NULL OR amount_brl = 0 ORDER BY instrument",
    )
    assert rows == [("Finame", Decimal("0.00"), 1000), ("Notas promissórias", None, None)]
    assert query(tmp_path / "wh.duckdb", "SELECT last_year FROM maturity_bucket WHERE first_year = 2031") == [(None,)]


def test_the_amount_basis_is_the_one_of_the_record(tmp_path):
    build(FIXTURES, tmp_path / "wh.duckdb")
    rows = query(tmp_path / "wh.duckdb", "SELECT amount_basis, count(*) FROM maturity_bucket GROUP BY 1 ORDER BY 1")
    assert rows == [("carrying", 3), ("not_stated", 1), ("undiscounted", 4)]


def test_a_schedule_with_leases_is_marked(tmp_path):
    build(FIXTURES, tmp_path / "wh.duckdb")
    rows = query(tmp_path / "wh.duckdb", "SELECT quote FROM maturity_bucket WHERE includes_leases")
    assert rows == [("2025: R$ 12,3 milhões",)]


def test_a_quote_is_stored_exactly(tmp_path, facts):
    quote = "  \0Debêntures\u2028 5ª\u00a0emissão \ufffe\t'x' \"y\"\r\n1.234.567  "
    add(facts, "debt_line", quote=quote)
    build(facts, tmp_path / "wh.duckdb")
    assert (quote,) in query(tmp_path / "wh.duckdb", "SELECT quote FROM debt_line")


def test_amounts_are_exact(tmp_path, facts):
    # 0.1 + 0.2 style numbers and 18 whole digits: a float loses both.
    add(facts, "debt_line", amount_brl="300.30", amount_as_written="0.3003")
    add(facts, "debt_line", amount_brl="123456789012345678.91", amount_as_written="12345678901234.567891", unit_factor=1000)
    add(facts, "debt_line", amount_brl="123456789012345.67", amount_as_written="123456789012.34567")
    report = build(facts, tmp_path / "wh.duckdb")
    assert report.dropped("debt_line") == {"amount_mismatch": 1}  # 12345678901234.567891 x 1000 has 3 decimal places
    stored = {amount for (amount,) in query(tmp_path / "wh.duckdb", "SELECT amount_brl FROM debt_line")}
    assert {Decimal("300.30"), Decimal("123456789012345.67")} <= stored


def test_a_python_float_is_refused():
    with pytest.raises(ValueError, match="JSON number"):
        DebtLineRecord(**{**read(FIXTURES, "debt_line")[0], "amount_brl": 1234567000.0})


def test_page_keeps_hash_and_length_only(tmp_path):
    build(FIXTURES, tmp_path / "wh.duckdb")
    text = read(FIXTURES, "page")[0]["text"]
    row = query(tmp_path / "wh.duckdb", "SELECT * FROM page WHERE page = 41")
    assert row == [(9000012, 41, hashlib.sha256(text.encode()).hexdigest(), len(text))]


def test_started_at_is_the_time_of_the_record(tmp_path):
    build(FIXTURES, tmp_path / "wh.duckdb")
    rows = query(tmp_path / "wh.duckdb", "SELECT started_at, cost_usd FROM extraction_run WHERE run_id = 'run-beta-vision'")
    assert rows == [(datetime(2026, 1, 5, 12, 5, 0, 250000), None)]


# AC5: the command and its check


def test_the_command_builds_and_checks(tmp_path, capsys):
    out = tmp_path / "new" / "wh.duckdb"
    assert main(["--facts", str(FIXTURES), "--out", str(out), "--check"]) == 0
    printed = capsys.readouterr().out
    assert "debt_line: 8 loaded, 0 dropped" in printed and "no orphan" in printed
    assert query(out, "SELECT count(*) FROM debt_line") == [(8,)]


def test_the_command_fails_with_1(tmp_path, facts, capsys):
    add(facts, "debt_line", id_doc=8888)
    assert main(["--facts", str(facts), "--out", str(tmp_path / "wh.duckdb")]) == 1
    assert "id_doc=8888" in capsys.readouterr().err
    assert main(["--facts", str(tmp_path / "nowhere"), "--out", str(tmp_path / "wh.duckdb")]) == 1
    assert not (tmp_path / "wh.duckdb").exists()


def test_the_check_covers_every_link_and_finds_an_orphan(tmp_path, monkeypatch):
    build(FIXTURES, tmp_path / "wh.duckdb")
    with duckdb.connect(str(tmp_path / "wh.duckdb")) as con:
        assert check_links(con) == 16
        # DuckDB refuses an orphan in a declared foreign key, so the orphans are in tables that declare none.
        con.execute("CREATE TABLE child (a INTEGER, b INTEGER); INSERT INTO child VALUES (1, 1), (1, 2), (1, NULL)")
        con.execute("CREATE TABLE parent (x INTEGER, y INTEGER); INSERT INTO parent VALUES (1, 1)")
        link = ForeignKey("child", ("a", "b"), "parent", ("x", "y"))
        assert count_orphans(con, link) == 1
        monkeypatch.setattr(build_module, "foreign_keys", lambda _: [link])
        with pytest.raises(LoadError, match=r"child \(a, b\): 1 rows with no parent"):
            check_links(con)
