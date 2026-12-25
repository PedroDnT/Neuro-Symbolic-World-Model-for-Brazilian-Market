"""Contracts of the JSONL records that the loader reads, 1 class per table of schema.sql.

A record is accepted as it is or refused; nothing is coerced. An amount is a JSON number or a plain decimal
string ("1234.5"), never a Python float, because a float is not exact. In a fact or a run, a value that the
document does not give is an explicit null: a missing key is an error. The primary key of a fact is computed
here, so a record must not carry one.

A writer can build these objects and write `record.model_dump_json()`: the loader reads it back unchanged.
"""
from __future__ import annotations

import hashlib
import json
import re
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Annotated, Any, ClassVar, Literal, Optional

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field, model_validator
from pydantic_core import PydanticCustomError

MAX_INT = 2**31 - 1  # INTEGER in DuckDB


def _exact(value: Any) -> Any:
    if isinstance(value, Decimal):
        return value
    if isinstance(value, int) and not isinstance(value, bool):
        return Decimal(value)
    if isinstance(value, str) and re.fullmatch(r"-?[0-9]+(\.[0-9]+)?", value):
        return Decimal(value)
    raise PydanticCustomError("not_exact_number", "must be a JSON number or a plain decimal string")


def _whole(value: Any) -> Any:
    # A Literal compares with ==, so it would take true for 1.
    if type(value) is int:
        return value
    raise PydanticCustomError("not_whole_number", "must be a whole JSON number")


def _iso_date(value: Any) -> Any:
    if isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        return date.fromisoformat(value)
    if type(value) is date:
        return value
    raise PydanticCustomError("not_iso_date", "must be a date written YYYY-MM-DD")


def _utc(value: Any) -> Any:
    pattern = r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(\.[0-9]{1,6})?(Z|\+00:00)"
    if isinstance(value, str) and re.fullmatch(pattern, value):
        return datetime.fromisoformat(value)
    if isinstance(value, datetime) and value.tzinfo == timezone.utc:
        return value
    raise PydanticCustomError("not_utc_time", "must be a UTC time written YYYY-MM-DDTHH:MM:SSZ")


def _storable(value: str) -> str:
    if not value.strip():
        raise PydanticCustomError("blank_text", "must not be blank; use null when the document gives nothing")
    if any("\ud800" <= char <= "\udfff" for char in value):
        raise PydanticCustomError("lone_surrogate", "holds half of a character, which UTF-8 cannot store")
    return value


Text = Annotated[str, AfterValidator(_storable)]
Positive = Annotated[int, Field(ge=1, le=MAX_INT)]
Year = Annotated[int, Field(ge=1990, le=2200)]
Date = Annotated[date, BeforeValidator(_iso_date)]
UtcTime = Annotated[datetime, BeforeValidator(_utc)]
# The digits match the DECIMAL columns, because DuckDB rounds a value with more decimal places in silence.
AmountBrl = Annotated[Decimal, BeforeValidator(_exact), Field(ge=0, max_digits=20, decimal_places=2)]
AmountAsWritten = Annotated[Decimal, BeforeValidator(_exact), Field(ge=0, max_digits=20, decimal_places=6)]
CostUsd = Annotated[Decimal, BeforeValidator(_exact), Field(ge=0, max_digits=12, decimal_places=6)]
Level = Annotated[Decimal, BeforeValidator(_exact), Field(max_digits=18, decimal_places=6)]
UnitFactor = Annotated[Literal[1, 1000, 1000000], BeforeValidator(_whole)]
UnitBasis = Literal["stated", "inferred"]


class Record(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", frozen=True)

    def row(self) -> dict[str, Any]:
        """The record as column -> value."""
        return self.model_dump()


class CompanyRecord(Record):
    cd_cvm: Positive
    name: Text
    cnpj: Optional[Annotated[str, Field(pattern=r"^[0-9]{14}$")]] = None


class DocumentRecord(Record):
    id_doc: Positive
    cd_cvm: Positive
    version: Positive
    received: Date
    doc_type: Optional[Literal["DFP", "ITR", "FRE"]] = None
    reference_date: Optional[Date] = None


class PageRecord(Record):
    """A line of the page store, or the same line with `text_length` in place of `text`.

    The warehouse keeps the hash and the length, not the text: auto-ontology samples column values, and a
    page of free text would be noise there. It does not keep `located_by` either: these are the rules that
    chose the page, and only the page store holds them. `cd_cvm`, `version` and `received` are only compared
    with the document.
    """

    cd_cvm: Positive
    id_doc: Positive
    version: Positive
    received: Date
    page: Positive
    located_by: Optional[list[str]] = None
    text_sha256: Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
    text: Optional[str] = None
    text_length: Optional[Annotated[int, Field(ge=0, le=MAX_INT)]] = None

    @model_validator(mode="after")
    def _text_agrees(self) -> "PageRecord":
        if self.text is None:
            if self.text_length is None:
                raise PydanticCustomError("no_text_length", "needs text or text_length")
            return self
        if hashlib.sha256(self.text.encode()).hexdigest() != self.text_sha256:
            raise PydanticCustomError("hash_mismatch", "text_sha256 is not the hash of text")
        if self.text_length not in (None, len(self.text)):
            raise PydanticCustomError("length_mismatch", "text_length is not the length of text")
        return self

    def row(self) -> dict[str, Any]:
        length = self.text_length if self.text is None else len(self.text)
        return {"id_doc": self.id_doc, "page": self.page, "text_sha256": self.text_sha256, "text_length": length}


class RunRecord(Record):
    run_id: Text
    cd_cvm: Positive
    id_doc: Optional[Positive]
    model: Text
    reader: Literal["text", "vision"]
    prompt_version: Text
    started_at: UtcTime
    status: Literal["ok", "no_document", "no_sections", "refused", "failed"]
    cost_usd: Optional[CostUsd]

    @model_validator(mode="after")
    def _document_matches_status(self) -> "RunRecord":
        if (self.id_doc is None) != (self.status == "no_document"):
            raise PydanticCustomError("document_status_mismatch", "id_doc is null only with status no_document")
        return self

    def row(self) -> dict[str, Any]:
        return {**self.model_dump(), "started_at": self.started_at.replace(tzinfo=None)}


def _canonical(value: Any) -> Any:
    if isinstance(value, Decimal):
        return format(value.normalize(), "f")  # 10 and 10.00 are the same amount
    return value


class FactRecord(Record):
    """What every fact carries: where it was read, by which run, and the quote that proves it."""

    id_column: ClassVar[str]

    cd_cvm: Positive
    id_doc: Positive
    page: Positive
    run_id: Text
    quote: Text
    # 2 for the second of 2 equal lines that a page really prints. Without it the second one is a duplicate.
    occurrence: Positive = 1

    def key(self) -> str:
        """The primary key: a hash of every field, so any difference in content or source gives another key."""
        fields = {name: _canonical(value) for name, value in self.model_dump().items()}
        text = json.dumps(fields, sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(text.encode()).hexdigest()[:32]

    def row(self) -> dict[str, Any]:
        return {self.id_column: self.key(), **self.model_dump()}


def _check_amount(record: "DebtLineRecord | MaturityBucketRecord") -> None:
    """Raise unless the 4 amount fields are all null, or all given with amount_brl exactly the product."""
    parts = (record.amount_brl, record.amount_as_written, record.unit_factor, record.unit_basis)
    if all(part is None for part in parts):
        return
    if any(part is None for part in parts):
        raise PydanticCustomError(
            "amount_incomplete", "amount_brl, amount_as_written, unit_factor and unit_basis go together"
        )
    # At most 20 digits times 7 digits: exact within the 28 digits of the default decimal context.
    if record.amount_brl != record.amount_as_written * record.unit_factor:
        raise PydanticCustomError("amount_mismatch", "amount_brl is not amount_as_written times unit_factor")


class DebtLineRecord(FactRecord):
    id_column = "debt_line_id"

    indexer: Literal["CDI", "SELIC", "IPCA", "TJLP_TLP", "USD", "EUR", "OTHER_FX", "FIXED", "OTHER"]
    currency: Optional[Annotated[str, Field(pattern=r"^[A-Z]{3}$")]]
    amount_brl: Optional[AmountBrl]
    amount_as_written: Optional[AmountAsWritten]
    unit_factor: Optional[UnitFactor]
    unit_basis: Optional[UnitBasis]
    swapped_to_cdi: bool
    lender: Optional[Text]
    instrument: Optional[Text]
    stated_rate: Optional[Text]

    @model_validator(mode="after")
    def _consistent(self) -> "DebtLineRecord":
        _check_amount(self)
        if self.indexer == "OTHER_FX":
            agrees = self.currency not in ("BRL", "USD", "EUR")
        else:
            agrees = self.currency == (self.indexer if self.indexer in ("USD", "EUR") else "BRL")
        if not agrees:
            raise PydanticCustomError("currency_mismatch", "currency does not agree with indexer")
        return self


class MaturityBucketRecord(FactRecord):
    id_column = "maturity_bucket_id"

    period_label: Text
    first_year: Year
    last_year: Optional[Year]
    amount_brl: AmountBrl
    amount_as_written: AmountAsWritten
    unit_factor: UnitFactor
    unit_basis: UnitBasis

    @model_validator(mode="after")
    def _consistent(self) -> "MaturityBucketRecord":
        _check_amount(self)
        if self.last_year is not None and self.last_year < self.first_year:
            raise PydanticCustomError("years_reversed", "last_year is before first_year")
        return self


class CovenantRecord(FactRecord):
    id_column = "covenant_id"

    metric: Literal["net_debt_to_ebitda", "ebitda_to_interest", "current_ratio", "debt_to_equity", "other"]
    metric_as_written: Text
    comparator: Literal["<=", "<", ">=", ">"]
    threshold: Level
    current_level: Optional[Level]
    level_unit: Literal["times", "percent"]
    test_frequency: Literal["monthly", "quarterly", "semiannual", "annual", "other", "not_stated"]
    instrument: Optional[Text]
    compliance_status: Literal["complied", "breached", "waived", "not_stated"]


# Table -> contract, parents first. The input file of a table is <table>.jsonl.
CONTRACTS: dict[str, type[Record]] = {
    "company": CompanyRecord,
    "document": DocumentRecord,
    "page": PageRecord,
    "extraction_run": RunRecord,
    "debt_line": DebtLineRecord,
    "maturity_bucket": MaturityBucketRecord,
    "covenant": CovenantRecord,
}
FACT_TABLES = tuple(table for table, contract in CONTRACTS.items() if issubclass(contract, FactRecord))
