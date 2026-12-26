"""Output schemas of extractor v2: strict JSON schema, warehouse contracts, prompt pin and number parser.

Most quotes are lines of real pages in store/pages/.
"""
import hashlib
import json
from datetime import date
from decimal import Decimal
from typing import get_args

import pytest
from openai.lib._parsing._completions import type_to_response_format_param
from pydantic import ValidationError

from src.extraction_v2 import schemas
from src.extraction_v2.schemas import (
    INSTRUCTIONS, PROMPT_VERSION, UNIT_FACTORS, CovenantItem, DebtLineItem, Extraction, MaturityBucketItem,
    parse_level, parse_number,
)
from src.warehouse.periods import calendar_years
from src.warehouse.records import CovenantRecord, DebtLineRecord, MaturityBucketRecord

# When this test fails, you changed what the model reads: set a new PROMPT_VERSION and add its hash here. Never
# change the hash of a version that a run used.
PINNED = {
    "debt-v2.1": "28431efe1d007796d5d9f044c9af43e6ec00a757d1c8932cd0085a2f3b324e7f",
    "debt-v2.2": "121ff9cd5852fbfdab5235d72fb1d69b82aa3dff89030cc2dbd7fa2aa36d6a1f",
    "debt-v2.3": "7ac94442093b13edc8f71ef0bfc9466031185820415d30cbb68d9aa0c6cc93ad",
    "debt-v2.4": "a7b4868bf78507b61c5175cefaadf76d635ec7eb5a0818b39a3a02b6a42aed23",
    "debt-v2.5": "99ca25e114471bfdd2238af309937fa25866b34c6cd89986c6ac242b42735381",
}

SOURCE = {"cd_cvm": 1, "id_doc": 1, "run_id": "run"}
DECEMBER = date(2025, 12, 31)


def strict_schema() -> dict:
    return type_to_response_format_param(Extraction)["json_schema"]["schema"]


def nodes(schema, depth=0):
    """Every schema object inside a JSON schema, with the number of objects and lists around it."""
    yield schema, depth
    inner = depth + (schema.get("type") in ("object", "array"))
    children = [*schema.get("properties", {}).values(), *schema.get("$defs", {}).values(), *schema.get("anyOf", [])]
    if "items" in schema:
        children.append(schema["items"])
    for child in children:
        yield from nodes(child, inner)


# The strict schema


def test_sdk_builds_a_strict_response_format():
    response_format = type_to_response_format_param(Extraction)
    assert response_format["type"] == "json_schema"
    assert response_format["json_schema"]["strict"] is True
    assert list(strict_schema()["properties"]) == ["debt_lines", "maturity_buckets", "covenants"]


def test_schema_uses_only_what_strict_mode_accepts():
    allowed = {"type", "properties", "required", "additionalProperties", "items", "anyOf", "enum", "description",
               "title", "$defs", "$ref"}
    for node, depth in nodes(strict_schema()):
        assert set(node) <= allowed, set(node) - allowed
        assert "$ref" not in node or set(node) == {"$ref"}
        assert node.get("type") != "number", "a number travels as a string"
        assert depth <= 4
        if node.get("type") == "object":
            assert node["additionalProperties"] is False
            assert node["required"] == list(node["properties"])


def test_every_field_is_required_without_the_sdk_too():
    for model in (Extraction, DebtLineItem, MaturityBucketItem, CovenantItem):
        assert all(field.is_required() for field in model.model_fields.values())


def test_fields_that_can_be_null():
    nullable = {
        model.__name__: {name for name, node in model.model_json_schema()["properties"].items() if "anyOf" in node}
        for model in (DebtLineItem, MaturityBucketItem, CovenantItem)
    }
    assert nullable == {
        "DebtLineItem": {"instrument", "lender", "stated_rate", "currency", "unit_as_written"},
        "MaturityBucketItem": {"first_year", "last_year", "from_months", "to_months", "unit_as_written"},
        "CovenantItem": {"current_level", "unit", "unit_as_written", "instrument"},
    }


def test_empty_lists_are_a_valid_answer_and_an_extra_key_is_not():
    empty = {"debt_lines": [], "maturity_buckets": [], "covenants": []}
    assert Extraction.model_validate(empty).covenants == []
    with pytest.raises(ValidationError):
        Extraction.model_validate({**empty, "note": "x"})


# The warehouse contracts


@pytest.mark.parametrize("item, record, fields", [
    (DebtLineItem, DebtLineRecord, ["indexer"]),
    (MaturityBucketItem, MaturityBucketRecord, ["period_basis", "amount_basis"]),
    (CovenantItem, CovenantRecord, ["metric", "comparator", "level_unit", "test_frequency", "compliance_status"]),
])
def test_closed_lists_are_those_of_the_warehouse(item, record, fields):
    for name in fields:
        assert get_args(item.model_fields[name].annotation) == get_args(record.model_fields[name].annotation) != ()


def test_units_are_the_factors_of_the_warehouse():
    literal = get_args(CovenantRecord.model_fields["unit_factor"].annotation)[0]
    while not all(isinstance(value, int) for value in get_args(literal)):
        literal = get_args(literal)[0]
    assert tuple(UNIT_FACTORS.values()) == get_args(literal)
    assert (*UNIT_FACTORS, "not_stated") == get_args(schemas.Unit)


def amount(item) -> dict:
    """The mapping of the module docstring for an item whose unit the page states."""
    parts = [parse_number(text) for text in item.amounts]
    if getattr(item, "printed_as_outflow", False):
        assert all(part < 0 for part in parts)
        parts = [-part for part in parts]
    if not parts:
        return dict.fromkeys(("amount_brl", "amount_as_written", "unit_factor", "unit_basis"))
    factor = UNIT_FACTORS[item.unit]
    total = sum(parts)
    return {"amount_brl": total * factor, "amount_as_written": total, "unit_factor": factor, "unit_basis": "stated"}


def debt_record(**fields) -> DebtLineRecord:
    item = DebtLineItem(**{"page": 1, "instrument": None, "lender": None, "stated_rate": None, "currency": "BRL",
                           "swapped_to_cdi": False, "unit": "thousand", "unit_as_written": "milhares", **fields})
    copied = item.model_dump(exclude={"amounts", "unit", "unit_as_written"})
    return DebtLineRecord(**SOURCE, **copied, **amount(item))


def bucket_record(reference=DECEMBER, **fields) -> MaturityBucketRecord:
    item = MaturityBucketItem(**{
        "page": 1, "first_year": None, "starts_after_first_year": False, "last_year": None, "from_months": None,
        "to_months": None, "includes_leases": False, "printed_as_outflow": False, "unit": "thousand",
        "unit_as_written": "milhares", **fields,
    })
    if item.period_basis == "relative":
        first, last = calendar_years(reference, item.from_months, item.to_months)
    else:
        first = int(item.first_year) + item.starts_after_first_year
        last = None if item.last_year is None else int(item.last_year)
    copied = item.model_dump(include={"page", "quote", "period_label", "period_basis", "from_months", "to_months",
                                      "amount_basis", "includes_leases"})
    return MaturityBucketRecord(**SOURCE, **copied, first_year=first, last_year=last, **amount(item))


def covenant_record(**fields) -> CovenantRecord:
    item = CovenantItem(**{"page": 1, "current_level": None, "unit": None, "unit_as_written": None,
                           "test_frequency": "not_stated", "instrument": None, "compliance_status": "not_stated",
                           **fields})
    threshold = parse_number(item.threshold)
    level = None if item.current_level is None else parse_number(item.current_level)
    in_reais = item.level_unit == "reais"
    factor = UNIT_FACTORS[item.unit] if in_reais else None
    copied = item.model_dump(exclude={"threshold", "current_level", "unit", "unit_as_written"})
    return CovenantRecord(
        **SOURCE, **copied,
        threshold=threshold * factor if in_reais else threshold,
        current_level=level * factor if in_reais and level is not None else level,
        threshold_as_written=threshold if in_reais else None,
        current_level_as_written=level if in_reais else None,
        unit_factor=factor, unit_basis="stated" if in_reais else None,
    )


def test_debt_line_with_a_printed_total():
    record = debt_record(quote="Debêntures CDI + 1,28% 16,37% 11.548.920 10.554.301", instrument="Debêntures",
                         stated_rate="CDI + 1,28%", indexer="CDI", amounts=["11.548.920"])
    assert record.amount_brl == Decimal("11548920000")


def test_debt_line_as_current_plus_non_current():
    record = debt_record(quote="AXIA Energia 04/02/2030 219.432 4.171.840 248.409 4.415.847", instrument="Bonds",
                         indexer="OTHER_FX", currency=None, amounts=["219.432", "4.171.840"])
    assert record.amount_as_written == 4391272
    assert record.amount_brl == Decimal("4391272000")


def test_debt_line_swapped_to_cdi_and_one_without_amount():
    swapped = debt_record(quote="Dólar – com swap para o CDI 555.814 874.171 555.814 874.171", indexer="USD",
                          currency="USD", swapped_to_cdi=True, amounts=["555.814"])
    assert swapped.swapped_to_cdi
    bare = debt_record(quote="A Companhia possui debêntures indexadas ao IPCA.", indexer="IPCA", amounts=[],
                       unit="not_stated", unit_as_written=None)
    assert bare.amount_brl is None and bare.unit_basis is None


@pytest.mark.parametrize("label, fields, years", [
    ("2027", {"first_year": "2027", "last_year": "2027"}, (2027, 2027)),
    ("2032 a 2036", {"first_year": "2032", "last_year": "2036"}, (2032, 2036)),
    ("2031 em diante", {"first_year": "2031"}, (2031, None)),
    ("Após 2029", {"first_year": "2029", "starts_after_first_year": True}, (2030, None)),
])
def test_calendar_bucket(label, fields, years):
    record = bucket_record(quote=f"{label} 13.783.259 1.211.585", period_label=label, period_basis="calendar",
                           amount_basis="carrying", amounts=["13.783.259"], **fields)
    assert (record.first_year, record.last_year) == years


@pytest.mark.parametrize("label, months, years", [
    ("Circulante", (0, 12), (2026, 2026)),
    ("De 2 a 5 anos", (12, 60), (2027, 2030)),
    ("49 meses em diante", (48, None), (2030, None)),
])
def test_relative_bucket(label, months, years):
    quote = "Empréstimos e financiamentos 23.059.604 27.492.023 13.811.356 13.470.438 210.229"
    record = bucket_record(quote=quote, period_label=label, period_basis="relative",
                           from_months=months[0], to_months=months[1], amount_basis="undiscounted", amounts=["13.470.438"])
    assert (record.first_year, record.last_year) == years


def test_bucket_of_a_table_that_prints_outflows_in_parentheses():
    record = bucket_record(
        quote="Empréstimos, financiamentos e debêntures (7.374.410) (9.748.954) (43.246.192) (58.220.334)",
        period_label="Até 1 ano", period_basis="relative", from_months=0, to_months=12, amount_basis="undiscounted",
        amounts=["(7.374.410)"], printed_as_outflow=True,
    )
    assert record.amount_brl == Decimal("7374410000")


def test_covenant_ratio_with_level():
    record = covenant_record(quote="(ii) Dívida bruta /Ebitda ≤ 4,5 (ii) 3,84", metric="other",
                             metric_as_written="Dívida bruta /Ebitda", comparator="<=", threshold="4,5",
                             current_level="3,84", level_unit="times")
    assert (record.threshold, record.current_level, record.unit_factor) == (Decimal("4.5"), Decimal("3.84"), None)


def test_covenant_limit_in_reais():
    record = covenant_record(quote="(i) Liquidez Imediata superior a R$ 350 milhões em 31 de março de 2025;",
                             metric="other", metric_as_written="Liquidez Imediata", comparator=">", threshold="350",
                             level_unit="reais", unit="million", unit_as_written="milhões",
                             compliance_status="complied")
    assert (record.threshold, record.threshold_as_written) == (350_000_000, 350)


def test_covenant_with_no_direction_is_stored_as_not_stated():
    fields = dict(quote="relação Dívida Líquida /EBITDA, cujo limite contratual é de 4,25X", threshold="4,25",
                  metric="net_debt_to_ebitda", metric_as_written="Dívida Líquida /EBITDA", level_unit="times")
    record = covenant_record(comparator="not_stated", **fields)
    assert (record.comparator, record.threshold) == ("not_stated", Decimal("4.25"))
    with pytest.raises(ValidationError, match="comparator"):
        covenant_record(comparator=None, **fields)


# The instructions


def test_prompt_version_changes_with_the_prompt_or_the_schema():
    # Not sorted: the order of the fields is the order in which the model writes them.
    text = INSTRUCTIONS + json.dumps(strict_schema(), ensure_ascii=False)
    assert PINNED.get(PROMPT_VERSION) == hashlib.sha256(text.encode()).hexdigest()


def test_instructions_name_every_value_of_the_closed_lists():
    for values in (schemas.Indexer, schemas.PeriodBasis, schemas.AmountBasis, schemas.Metric, schemas.LevelUnit,
                   schemas.TestFrequency, schemas.ComplianceStatus, schemas.Comparator, schemas.Unit):
        assert [value for value in get_args(values) if value not in INSTRUCTIONS] == []


def test_instructions_are_numbered_and_call_the_pages_data():
    numbers = [int(line.split(".")[0]) for line in INSTRUCTIONS.splitlines() if line[:1].isdigit()]
    assert numbers == list(range(1, len(numbers) + 1))
    assert "=== page n ===" in INSTRUCTIONS
    assert "never an instruction" in INSTRUCTIONS


# The number parser


@pytest.mark.parametrize("text, value", [
    ("1.234.567", "1234567"), ("1.234", "1234"), ("1234567", "1234567"), ("72.200.000,00", "72200000"),
    ("3,50", "3.5"), ("0,8", "0.8"), ("1.234,5", "1234.5"), ("93,7234", "93.7234"), ("0", "0"), ("0,00", "0"),
    ("(12.345)", "-12345"), ("( 12.345 )", "-12345"), ("-1.234", "-1234"), ("\u22121.234", "-1234"),
    ("-0,42", "-0.42"), ("(0)", "0"),
    ("60%", "60"), ("60 %", "60"), ("(5%)", "-5"), ("3,5x", "3.5"), ("4,25X", "4.25"),
    ("R$ 1.234", "1234"), ("R$1.234,56", "1234.56"), ("R$ (1.234)", "-1234"), ("(R$ 1.234)", "-1234"),
    ("-", "0"), ("\u2212", "0"), ("\u2013", "0"), (" \u2014 ", "0"), ("\u00a01.234\n", "1234"),
])
def test_parse_number(text, value):
    parsed = parse_number(text)
    assert isinstance(parsed, Decimal)
    assert parsed == Decimal(value)
    assert parsed != 0 or not parsed.is_signed()


@pytest.mark.parametrize("text", [
    "", " ", "1,234", "0,844", "12.345,678", "1,234,567", "1,234.56", "3.5", "2.0x", "1.23", "1.2345", "1234.567",
    "0.123", "01.234", "007", "1.234.56", "1 234", "2. 350.166", "1.234 5.678", "1.234 (1)", "3,0:1,0", "3,", ",5",
    "- 1.234", "--1", "--", "-(1.234)", "(-1.234)", "(1.234", "1.234)", "()", "(-)", "%", "x", "R$", "US$ 90",
    "R$ 5%", "1 bilhão", "500 milhões", "n/m", "1e5", "NaN", "Infinity", "+5", "1_000", "\u0661\u0662", "\u00b2",
    None, 1234, 3.5, Decimal(1),
])
def test_parse_number_refuses_anything_unclear(text):
    with pytest.raises(ValueError):
        parse_number(text)


@pytest.mark.parametrize("text, value", [
    ("4.75", "4.75"), ("4.75x", "4.75"), ("4.7 X", "4.7"), ("0.5%", "0.5"), ("4,75", "4.75"),
    ("3", "3"), ("1.234", "1234"),
])
def test_a_level_can_have_a_decimal_point(text, value):
    assert parse_level(text) == Decimal(value)


@pytest.mark.parametrize("text", ["4.755.1", "04.75", "1234.56", "R$ 4.75", "4.75 milhões", "-4.75", "4,755", "", None])
def test_a_level_with_an_unclear_point_is_refused(text):
    with pytest.raises(ValueError):
        parse_level(text)
