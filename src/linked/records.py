"""Contracts of the JSONL records that the linked store reads, 1 class per table of schema.sql.

A record is accepted or refused; no value is guessed. The only changes are to a CNPJ: its punctuation is removed, and
a bad one (zeros, wrong length, bad check digits) becomes null and is counted where it is only a link. Where it is a
key, or the only subject of the row, the row is refused. A row with a CPF, the tax number of a person, is always
refused, so no CPF is stored.

Amounts are JSON numbers or plain decimal strings, dates are YYYY-MM-DD. In a relation or a fact, a value that the
source does not give is an explicit null; only the evidence fields that do not apply can be left out. A key that is a
hash is computed here, so a record must not carry one. `record.model_dump_json()` writes a line that reads back equal.
"""
from __future__ import annotations

import hashlib
import json
import re
from decimal import Decimal
from typing import Annotated, Any, ClassVar, Literal, Optional

from pydantic import AfterValidator, BeforeValidator, ConfigDict, Field, ValidationInfo, model_validator
from pydantic_core import PydanticCustomError

from src.warehouse.records import MAX_INT, Date, Level, Positive, _exact
from src.warehouse.records import Record as StrictRecord
from src.warehouse.records import Text as AnyText

QUOTE_LIMIT = 300
EVIDENCE = (
    "source", "source_id", "version", "page", "quote", "source_file", "row_key", "reader", "reader_version"
)
CNPJ_WEIGHTS = (6, 5, 4, 3, 2, 9, 8, 7, 6, 5, 4, 3, 2)
CPF_WEIGHTS = (11, 10, 9, 8, 7, 6, 5, 4, 3, 2)
# A number printed exactly as a CPF is one, also with wrong check digits: no amount or phone number has this form.
PRINTED_CPF = re.compile(r"(?<!\d)\d{3}\.\d{3}\.\d{3}-\d{2}(?!\d)")
# The same groups with dots, spaces, a hyphen or nothing between them. It counts only with right check digits, and not
# inside a longer number such as 1.234.567 or a date. The lookahead lets 2 candidates overlap.
_GAP = r"[.\s\u2010-\u2013-]{0,3}"
CPF_CANDIDATE = re.compile(
    rf"(?<!\d)(?<!\d[.,/-])(?=(\d{{3}}{_GAP}\d{{3}}{_GAP}\d{{3}}{_GAP}\d{{2}})(?!\d|[.,/-]\d))"
)


def _check_digits_agree(digits: str, weights: tuple[int, ...]) -> bool:
    """Whether the last 2 digits are the modulo-11 check digits of the digits before them (CNPJ and CPF)."""
    for end in (len(digits) - 2, len(digits) - 1):
        rest = sum(int(digit) * weight for digit, weight in zip(digits[:end], weights[-end:])) % 11
        if int(digits[end]) != (0 if rest < 2 else 11 - rest):
            return False
    return True


def _is_cpf(digits: str) -> bool:
    return len(digits) == 11 and len(set(digits)) > 1 and _check_digits_agree(digits, CPF_WEIGHTS)


def check_cnpj(value: Any) -> tuple[Optional[str], Optional[str]]:
    """The 14 digits of a CNPJ and no fault, or None and the fault.

    The fault is cnpj_missing, cnpj_not_digits, cnpj_zeros, cnpj_wrong_length, cnpj_check_digits or cpf. A short
    number is not padded with zeros. 11 digits are a CPF, and so is a CPF that a source padded to 14 digits.
    """
    if value is None or value == "":
        return None, "cnpj_missing"
    digits = re.sub(r"[./\s-]", "", value) if isinstance(value, str) else ""
    if not re.fullmatch(r"[0-9]+", digits):
        return None, "cnpj_not_digits"
    if not digits.strip("0"):
        return None, "cnpj_zeros"
    if len(digits) == 11:
        return None, "cpf"
    if len(digits) != 14:
        return None, "cnpj_wrong_length"
    if not _check_digits_agree(digits, CNPJ_WEIGHTS):
        return None, "cpf" if digits.startswith("000") and _is_cpf(digits[3:]) else "cnpj_check_digits"
    return digits, None


def _key_cnpj(value: Any) -> str:
    cnpj, fault = check_cnpj(value)
    if fault:
        raise PydanticCustomError(fault, "is not a valid CNPJ")
    return cnpj


def _subject_cnpj(value: Any) -> Optional[str]:
    return None if value is None else _key_cnpj(value)


def _link_cnpj(value: Any, info: ValidationInfo) -> Optional[str]:
    """A bad CNPJ becomes null. The loader passes a list as context, which gets the field and the fault."""
    cnpj, fault = check_cnpj(value)
    if fault == "cpf":
        raise PydanticCustomError(fault, "is the number of a person")
    if fault and value is not None and info.context is not None:
        info.context.append(f"{info.field_name}: {fault}")
    return cnpj


def _no_cpf(value: str) -> str:
    candidates = (re.sub(r"\D", "", found) for found in CPF_CANDIDATE.findall(value))
    if PRINTED_CPF.search(value) or any(map(_is_cpf, candidates)):
        raise PydanticCustomError("cpf", "holds the number of a person")
    return value


KeyCnpj = Annotated[str, BeforeValidator(_key_cnpj)]
SubjectCnpj = Annotated[Optional[str], BeforeValidator(_subject_cnpj)]
LinkCnpj = Annotated[Optional[str], BeforeValidator(_link_cnpj)]
Text = Annotated[AnyText, AfterValidator(_no_cpf)]
Name = Annotated[Text, Field(max_length=200)]
Short = Annotated[Text, Field(max_length=60)]
Quote = Annotated[Text, Field(max_length=QUOTE_LIMIT)]
# A commercial note has a code of 11 characters. It starts with a letter, because 11 digits can be a CPF.
AssetCode = Annotated[str, Field(pattern=r"^([A-Z0-9]{4,10}|[A-Z][A-Z0-9]{10})$")]
Sha256 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
SourceName = Annotated[str, Field(pattern=r"^[a-z0-9_]+$")]
Metric = Literal[
    "net_debt_to_ebitda", "ebitda_to_interest", "current_ratio", "debt_to_equity", "equity", "cash", "other"
]
# CVM prints a stake with 8 decimals, and the column has them.
Percent = Annotated[Decimal, BeforeValidator(_exact), Field(ge=0, le=100, max_digits=11, decimal_places=8)]


def _canonical(value: Any) -> Any:
    return format(value.normalize(), "f") if isinstance(value, Decimal) else value


def _provider_key(cnpj: Optional[str], name: Optional[str]) -> Optional[str]:
    if cnpj:
        return f"cnpj:{cnpj}"
    return f"name:{name}" if name else None


class Record(StrictRecord):
    # The columns of uq_<table>.
    key: ClassVar[tuple[str, ...]]
    # The columns that the hash <table>_key is made of, when the key is a hash.
    natural_key: ClassVar[tuple[str, ...]] = ()

    def _with_key(self, row: dict[str, Any]) -> dict[str, Any]:
        parts = {name: _canonical(row[name]) for name in self.natural_key}
        text = json.dumps(parts, sort_keys=True, ensure_ascii=False, default=str)
        return {self.key[0]: hashlib.sha256(text.encode()).hexdigest()[:32], **row}


class CompanyRecord(Record):
    key = ("cnpj",)

    cnpj: KeyCnpj
    name: Name
    cd_cvm: Optional[Positive] = None


class ProviderRecord(Record):
    key = ("provider_key",)

    cnpj: LinkCnpj = None
    name: Name

    def row(self) -> dict[str, Any]:
        return {"provider_key": _provider_key(self.cnpj, self.name), **self.model_dump()}


class DocumentRecord(Record):
    key = ("source", "source_id", "version")

    source: SourceName
    source_id: AnyText
    version: Positive
    doc_type: Short
    company_cnpj: LinkCnpj = None
    reference_date: Optional[Date] = None
    received: Optional[Date] = None
    url: Optional[AnyText] = None
    file_sha256: Optional[Sha256] = None


class PageRecord(Record):
    key = ("source", "source_id", "version", "page")

    source: SourceName
    source_id: AnyText
    version: Positive
    page: Positive
    text_sha256: Sha256
    text_length: Annotated[int, Field(ge=0, le=MAX_INT)]


class EvidenceRecord(Record):
    """Where a row was read: document + page + quote, or source_file + row_key, and by which reader."""

    # The states that say that a document has no such statement: there is no quote, and the document is the evidence.
    no_quote_states: ClassVar[tuple[str, ...]] = ()

    source: Optional[SourceName] = None
    source_id: Optional[AnyText] = None
    version: Optional[Positive] = None
    page: Optional[Positive] = None
    quote: Optional[Quote] = None
    source_file: Optional[Name] = None
    row_key: Optional[Quote] = None
    reader: Name
    reader_version: Name

    @model_validator(mode="after")
    def _has_evidence(self) -> "EvidenceRecord":
        document = {part is not None for part in (self.source, self.source_id, self.version)}
        place = {part is not None for part in (self.page, self.quote)}
        table = {part is not None for part in (self.source_file, self.row_key)}
        if any(len(parts) == 2 for parts in (document, place, table)):
            raise PydanticCustomError("evidence_incomplete", "a part of the evidence is missing")
        if place == table == {True}:
            raise PydanticCustomError("evidence_of_2_kinds", "give a quote or a table row, not both")
        if table == {True} or place == document == {True}:
            return self
        if document == {True} and place == {False} and getattr(self, "state", None) in self.no_quote_states:
            return self
        raise PydanticCustomError("no_evidence", "needs document, page and quote, or source_file and row_key")


class _Subject(EvidenceRecord):
    """A row about 1 instrument or, when no instrument is named, about 1 company."""

    asset_code: Optional[AssetCode]
    company_cnpj: SubjectCnpj

    @model_validator(mode="after")
    def _one_subject(self) -> "_Subject":
        if (self.asset_code is None) == (self.company_cnpj is None):
            raise PydanticCustomError("not_1_subject", "needs asset_code or company_cnpj, and not both")
        return self


class InstrumentRecord(EvidenceRecord):
    key = ("asset_code",)

    asset_code: AssetCode
    issuer_cnpj: LinkCnpj = None
    isin: Optional[Annotated[str, Field(pattern=r"^[A-Z]{2}[A-Z0-9]{9}[0-9]$")]] = None
    issue: Optional[Short] = None
    series: Optional[Short] = None


class CompanyControlRecord(EvidenceRecord):
    key = ("parent_cnpj", "child_cnpj", "reference_date")

    parent_cnpj: KeyCnpj
    child_cnpj: KeyCnpj
    reference_date: Date
    stake_percent: Optional[Percent]

    @model_validator(mode="after")
    def _two_ends(self) -> "CompanyControlRecord":
        if self.parent_cnpj == self.child_cnpj:
            raise PydanticCustomError("same_company", "a company does not hold itself")
        return self


class ServiceRecord(_Subject):
    key = ("service_key",)
    natural_key = ("provider_key", "asset_code", "company_cnpj", "role", "start_date", "reference_date")

    provider_cnpj: LinkCnpj
    provider_name: Optional[Name]
    role: Literal["trustee", "auditor", "rating_agency"]
    start_date: Optional[Date]
    end_date: Optional[Date]
    reference_date: Optional[Date]

    @model_validator(mode="after")
    def _consistent(self) -> "ServiceRecord":
        if not (self.provider_cnpj or self.provider_name):
            raise PydanticCustomError("no_provider", "needs provider_cnpj or provider_name")
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise PydanticCustomError("dates_reversed", "end_date is before start_date")
        return self

    def row(self) -> dict[str, Any]:
        row = self.model_dump(exclude={"provider_cnpj", "provider_name"})
        return self._with_key({"provider_key": _provider_key(self.provider_cnpj, self.provider_name), **row})


class CovenantTestRecord(_Subject):
    key = ("covenant_test_key",)
    natural_key = (
        "source", "source_id", "version", "source_file", "row_key", "asset_code", "company_cnpj",
        "metric_as_written", "period_end", "index_owner", "occurrence",
    )
    no_quote_states = ("not_in_document", "unknown_layout")

    state: Literal["read", "no_covenant", "not_in_document", "not_received", "unknown_layout"]
    metric: Optional[Metric]
    metric_as_written: Optional[Name]
    comparator: Optional[Literal["<=", "<", ">=", ">", "not_stated"]]
    limit_value: Optional[Level]
    level: Optional[Level]
    level_unit: Optional[Literal["times", "percent", "reais"]]
    period_end: Optional[Date]
    result_as_printed: Optional[Name]
    breach_condition: Optional[Quote]
    index_owner: Optional[Literal["issuer", "guarantor", "not_stated"]]
    occurrence: Positive = 1

    @model_validator(mode="after")
    def _consistent(self) -> "CovenantTestRecord":
        no_number = self.limit_value is None and self.level is None
        if len({part is None for part in (self.metric, self.metric_as_written, self.index_owner)}) == 2:
            raise PydanticCustomError("metric_incomplete", "metric, metric_as_written and index_owner go together")
        if (self.limit_value is None) != (self.comparator is None):
            raise PydanticCustomError("limit_incomplete", "limit_value and comparator go together")
        if no_number != (self.level_unit is None):
            raise PydanticCustomError("unit_incomplete", "level_unit goes with limit_value or level")
        if self.metric is None and not no_number:
            raise PydanticCustomError("metric_missing", "a limit or a level needs its metric")
        if self.state == "read" and no_number:
            raise PydanticCustomError("nothing_read", "state read needs a limit or a level")
        if self.state == "not_received" and self.level is not None:
            raise PydanticCustomError("level_not_received", "state not_received has no level")
        values = (self.metric, self.result_as_printed, self.breach_condition)
        if self.state not in ("read", "not_received") and any(value is not None for value in values):
            raise PydanticCustomError("values_without_fact", "this state has no metric, result or breach condition")
        return self

    def row(self) -> dict[str, Any]:
        return self._with_key(self.model_dump())


class RatingClaimRecord(_Subject):
    key = ("rating_claim_key",)
    natural_key = (
        "source", "source_id", "version", "source_file", "row_key", "asset_code", "company_cnpj", "agency_key",
        "rating_date", "occurrence",
    )
    no_quote_states = ("not_stated", "unknown_layout")

    state: Literal["read", "no_rating", "not_stated", "unknown_layout"]
    agency_cnpj: LinkCnpj
    agency_name: Optional[Name]
    grade: Optional[Annotated[Text, Field(max_length=30)]]
    rating_date: Optional[Date]
    occurrence: Positive = 1

    @model_validator(mode="after")
    def _consistent(self) -> "RatingClaimRecord":
        if (self.state == "read") != (self.grade is not None):
            raise PydanticCustomError("grade_state_mismatch", "a grade goes with state read only")
        if self.state != "read" and (self.agency_cnpj or self.agency_name or self.rating_date):
            raise PydanticCustomError("values_without_fact", "this state has no agency and no date")
        return self

    def row(self) -> dict[str, Any]:
        row = self.model_dump(exclude={"agency_cnpj", "agency_name"})
        return self._with_key({"agency_key": _provider_key(self.agency_cnpj, self.agency_name), **row})


class AuditOpinionRecord(EvidenceRecord):
    key = ("audit_opinion_key",)
    natural_key = (
        "source", "source_id", "version", "source_file", "row_key", "company_cnpj", "reference_date", "occurrence"
    )

    company_cnpj: KeyCnpj
    reference_date: Date
    auditor_cnpj: LinkCnpj
    auditor_name: Optional[Name]
    opinion: Literal["unqualified", "qualified", "adverse", "disclaimer", "not_stated"]
    opinion_as_printed: Optional[Short]
    occurrence: Positive = 1

    @model_validator(mode="after")
    def _printed(self) -> "AuditOpinionRecord":
        if self.opinion != "not_stated" and self.opinion_as_printed is None:
            raise PydanticCustomError("opinion_not_printed", "needs opinion_as_printed")
        return self

    def row(self) -> dict[str, Any]:
        row = self.model_dump(exclude={"auditor_cnpj", "auditor_name"})
        return self._with_key({"auditor_key": _provider_key(self.auditor_cnpj, self.auditor_name), **row})


class WarehouseFact(Record):
    """A debt line, maturity bucket or covenant that src/warehouse accepted. Its own fields pass as they are.

    Only the adapter of load.py makes these records: the input is the directory format of src/warehouse. The key is
    the one of the warehouse.
    """

    model_config = ConfigDict(extra="allow")

    company_cnpj: KeyCnpj
    quote: Text


class DebtLineRecord(WarehouseFact):
    key = ("debt_line_id",)


class MaturityBucketRecord(WarehouseFact):
    key = ("maturity_bucket_id",)


class CovenantRecord(WarehouseFact):
    key = ("covenant_id",)


# Table -> contract, parents first. The input file of a table is <table>.jsonl.
CONTRACTS: dict[str, type[Record]] = {
    "company": CompanyRecord,
    "provider": ProviderRecord,
    "document": DocumentRecord,
    "page": PageRecord,
    "instrument": InstrumentRecord,
    "company_control": CompanyControlRecord,
    "service": ServiceRecord,
    "covenant_test": CovenantTestRecord,
    "rating_claim": RatingClaimRecord,
    "audit_opinion": AuditOpinionRecord,
    "debt_line": DebtLineRecord,
    "maturity_bucket": MaturityBucketRecord,
    "covenant": CovenantRecord,
}
WAREHOUSE_FACTS = tuple(table for table, contract in CONTRACTS.items() if issubclass(contract, WarehouseFact))
