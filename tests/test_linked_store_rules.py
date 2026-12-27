"""What the linked store refuses or sets to null, and how it counts it."""
import json
import shutil
from pathlib import Path

import duckdb
import pytest

from src.linked.load import load
from src.linked.records import CONTRACTS, check_cnpj

FIXTURES = Path(__file__).parent / "fixtures" / "linked"
CPF, PRINTED_CPF, PADDED_CPF = "12345678909", "123.456.789-09", "00012345678909"  # invented, with right check digits
ZEROS, BAD_DIGITS = "00000000000000", "11222333000180"


@pytest.fixture
def one(tmp_path):
    """Load the fixtures plus 1 changed copy of a record; return the report and all text of the store."""

    def _load(place, table, base=0, **changes):
        inputs = [
            Path(shutil.copytree(FIXTURES / name, tmp_path / name)) for name in ("trustee", "rating", "cvm", "dfp")
        ]
        path = tmp_path / place / f"{table}.jsonl"
        records = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
        with path.open("a", encoding="utf-8") as out:
            out.write(json.dumps({**records[base], **changes}, ensure_ascii=False) + "\n")
        with duckdb.connect() as con:
            report = load(con, inputs)
            return report, repr([con.execute(f"SELECT * FROM {name}").fetchall() for name in CONTRACTS])

    return _load


@pytest.mark.parametrize("value, expected", [
    ("11222333000181", ("11222333000181", None)),
    ("11.222.333/0001-81", ("11222333000181", None)),
    ("00000000000191", ("00000000000191", None)),  # its last 11 digits are also a right CPF
    (ZEROS, (None, "cnpj_zeros")),
    ("0", (None, "cnpj_zeros")),
    (BAD_DIGITS, (None, "cnpj_check_digits")),
    ("1222333000181", (None, "cnpj_wrong_length")),
    (11222333000181, (None, "cnpj_not_digits")),
    ("Exterior", (None, "cnpj_not_digits")),
    ("", (None, "cnpj_missing")),
    (CPF, (None, "cpf")),
    (PRINTED_CPF, (None, "cpf")),
    (PADDED_CPF, (None, "cpf")),
])
def test_check_cnpj(value, expected):
    assert check_cnpj(value) == expected


@pytest.mark.parametrize("place, table, changes, reason", [
    ("cvm", "company", {"cnpj": ZEROS}, "cnpj: cnpj_zeros"),
    ("cvm", "company_control", {"child_cnpj": ZEROS}, "child_cnpj: cnpj_zeros"),
    ("cvm", "company_control", {"child_cnpj": BAD_DIGITS}, "child_cnpj: cnpj_check_digits"),
    ("cvm", "company_control", {"stake_percent": "100.5"}, "stake_percent: less_than_equal"),
    ("cvm", "company_control", {"stake_percent": "99.999999999"}, "stake_percent: decimal_max_places"),
    ("cvm", "audit_opinion", {"company_cnpj": None}, "company_cnpj: cnpj_missing"),
    ("rating", "rating_claim", {"company_cnpj": ZEROS}, "company_cnpj: cnpj_zeros"),
    ("trustee", "document", {"source_id": "", "company_cnpj": None}, "source_id: blank_text"),
    ("trustee", "instrument", {"asset_code": "NC00EXMP00001"}, "asset_code: string_pattern_mismatch"),
    ("trustee", "instrument", {"asset_code": CPF}, "asset_code: string_pattern_mismatch"),
])
def test_a_bad_key_refuses_the_row(one, place, table, changes, reason):
    report, _ = one(place, table, **changes)
    assert dict(report.refused(table)) == {reason: 1} and len(report.refusals) == 1
    assert report.read[table] == report.loaded[table] + report.repeated[table] + 1
    assert f"refused 1 x {reason}" in str(report)


def test_the_code_of_a_commercial_note_has_11_characters(one):
    report, stored = one("trustee", "instrument", asset_code="NC00EXMP001")
    assert report.refusals == [] and "NC00EXMP001" in stored


@pytest.mark.parametrize("place, table, changes, why", [
    ("cvm", "provider", {"cnpj": ZEROS, "name": "Outra Firma"}, "cnpj: cnpj_zeros"),
    ("trustee", "document", {"source_id": "9", "company_cnpj": BAD_DIGITS}, "company_cnpj: cnpj_check_digits"),
    ("trustee", "instrument", {"asset_code": "EXMP31", "issuer_cnpj": ZEROS}, "issuer_cnpj: cnpj_zeros"),
])
def test_a_bad_link_becomes_null_and_is_counted(one, place, table, changes, why):
    report, _ = one(place, table, **changes)
    assert report.refusals == [] and dict(report.nulled[table]) == {why: 1}
    assert f"set to null 1 x {why}" in str(report)


@pytest.mark.parametrize("cpf", [CPF, PRINTED_CPF, PADDED_CPF])
@pytest.mark.parametrize("place, table, column", [
    ("cvm", "company", "cnpj"),
    ("cvm", "provider", "cnpj"),
    ("cvm", "service", "provider_cnpj"),
    ("cvm", "company_control", "child_cnpj"),
    ("trustee", "document", "company_cnpj"),
    ("trustee", "instrument", "issuer_cnpj"),
    ("trustee", "rating_claim", "agency_cnpj"),
])
def test_a_cpf_refuses_the_row_and_is_not_stored(one, place, table, column, cpf):
    report, stored = one(place, table, **{column: cpf})
    assert dict(report.refused(table)) == {f"{column}: cpf": 1}
    assert CPF not in stored and PRINTED_CPF not in stored
    assert cpf not in str(report)


@pytest.mark.parametrize("place, table, column", [
    ("trustee", "covenant_test", "quote"),
    ("trustee", "provider", "name"),
    ("cvm", "service", "row_key"),
    ("dfp", "debt_line", "quote"),
])
def test_a_cpf_inside_a_text_refuses_the_row(one, place, table, column):
    report, stored = one(place, table, **{column: f"Sócio {PRINTED_CPF}"})
    assert dict(report.refused(table)) == {f"{column}: cpf": 1}
    assert PRINTED_CPF not in stored


@pytest.mark.parametrize("form", [
    "529.982.247-25", "52998224725", "529982247-25", "529 982 247 25", "529.982.247 25", "529 982 247-25",
    "529.982.247 - 25", "529.982.24725", "529\u00a0982\u00a0247\u201325",
])
@pytest.mark.parametrize("text", ["{}", "Auditor {}.", "CPF:{}, sócio", "Sala 2 {}", "CPF-{}"])
def test_a_cpf_in_any_form_refuses_a_provider(one, form, text):
    report, stored = one("cvm", "provider", cnpj=None, name=text.format(form))
    assert dict(report.refused("provider")) == {"name: cpf": 1}
    assert form not in stored and form not in str(report)


@pytest.mark.parametrize("quote", [
    "Protocolo 52998224726",  # wrong check digits
    "Protocolo 529982247-26",
    "Contrato 529 982 247 26",
    "Total 1.529.982.247 25,00",  # the digits of a right CPF inside longer numbers
    "Saldo 529.982.247 25/03/2026",
    "Saldo 529.982.247 25,10",
    "Consolidado 13.204.168 7.648.470 5.864.600 7.643.378 6.669.031 33.266.117 74.295.764",
    "Emissão 9ª Série 125.000 250.000 15/06/2031 100.000 4,83 689.164 856.385 908.649 1.118.862",
    "Telefone (11) 98765-4321, 11 98765-4321 e 0800 123 4567",
    "CNPJ 11.222.333/0001-81 e 11222333000181",
])
def test_other_numbers_in_a_quote_are_not_a_cpf(one, quote):
    report, _ = one("trustee", "covenant_test", quote=quote, occurrence=2)
    assert report.refusals == [] and report.loaded["covenant_test"] == 3


def test_a_number_printed_as_a_cpf_is_refused_also_with_wrong_check_digits(one):
    report, _ = one("cvm", "provider", cnpj=None, name="Auditor 529.982.247-26")
    assert dict(report.refused("provider")) == {"name: cpf": 1}


NO_QUOTE = {"page": None, "quote": None}


@pytest.mark.parametrize("place, table, base, changes, reason", [
    ("trustee", "covenant_test", 0, NO_QUOTE, "no_evidence"),
    ("trustee", "covenant_test", 0, {"page": None}, "evidence_incomplete"),
    ("trustee", "covenant_test", 0, {"source": None, "source_id": None, "version": None}, "no_evidence"),
    ("trustee", "covenant_test", 0, {"source_file": "a.csv", "row_key": "1"}, "evidence_of_2_kinds"),
    ("trustee", "covenant_test", 1, {"state": "no_covenant"}, "no_evidence"),
    ("trustee", "rating_claim", 0, NO_QUOTE, "no_evidence"),
    ("trustee", "instrument", 0, NO_QUOTE, "no_evidence"),
    ("cvm", "company_control", 0, {"source_file": None, "row_key": None}, "no_evidence"),
    ("cvm", "audit_opinion", 0, {"row_key": None}, "evidence_incomplete"),
])
def test_a_row_with_no_evidence_is_refused(one, place, table, base, changes, reason):
    report, _ = one(place, table, base, **changes)
    assert dict(report.refused(table)) == {reason: 1}


@pytest.mark.parametrize("table, base, changes, reason", [
    ("rating_claim", 0, {"quote": "a" * 301}, "quote: too_long"),
    ("rating_claim", 0, {"grade": "a" * 31}, "grade: too_long"),
    ("rating_claim", 1, {"grade": "AAA"}, "grade_state_mismatch"),
    ("covenant_test", 0, {"breach_condition": "a" * 301}, "breach_condition: too_long"),
    ("covenant_test", 0, {"limit_value": None, "comparator": None, "level": None, "level_unit": None}, "nothing_read"),
    ("covenant_test", 0, {"state": "unknown_layout"}, "values_without_fact"),
    ("covenant_test", 0, {"state": "not_received"}, "level_not_received"),
    ("covenant_test", 0, {"company_cnpj": "11222333000181"}, "not_1_subject"),
    ("covenant_test", 0, {"asset_code": None}, "not_1_subject"),
])
def test_a_fact_that_does_not_agree_with_itself_is_refused(one, table, base, changes, reason):
    report, _ = one("trustee", table, base, **changes)
    assert dict(report.refused(table)) == {reason: 1}


def test_a_quote_of_300_characters_loads(one):
    report, _ = one("trustee", "rating_claim", quote="a" * 300, occurrence=2)
    assert report.refusals == [] and report.loaded["rating_claim"] == 4


def test_a_line_that_is_not_json_is_refused_and_counted(tmp_path):
    (tmp_path / "company.jsonl").write_text("{\n[]\n")
    with duckdb.connect() as con:
        report = load(con, [tmp_path])
    assert dict(report.refused("company")) == {"invalid_json": 1, "model_type": 1} and report.read["company"] == 2
