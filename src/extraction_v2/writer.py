"""From the saved replies of the model to the files that the warehouse loads.

An output directory holds 1 setting (model, reader, effort). build_outputs() reads only what is saved in it and the
page store, so it can run again at any time with no call:

    settings.json       the setting
    runs/<cd_cvm>.json  every call of the last run of a company: reply, tokens, cost, model as reported
    runs/previous/      the runs that failed and were tried again

and it writes, sorted and always the same for the same input:

    company.jsonl, document.jsonl, page.jsonl, extraction_run.jsonl, debt_line.jsonl, maturity_bucket.jsonl,
    covenant.jsonl      the records of src/warehouse/records.py
    dropped.json        every item that the check dropped, with its reason
    report.json         counts and cost for each company

page.jsonl holds text_length and the hash in place of the text: the text is already in the page store, and several
settings of the same companies are written side by side.
"""
from __future__ import annotations

import csv
import json
import os
from collections import Counter
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterable

from src.extraction_v2.check import CHECK_VERSION, CheckResult, check, count_by_reason
from src.extraction_v2.readers import read_text
from src.extraction_v2.schemas import Extraction
from src.pages.check import check_file
from src.pages.store import pages_path, read_index, read_pages
from src.warehouse.records import CONTRACTS, FACT_TABLES, CompanyRecord, DocumentRecord, PageRecord, Record, RunRecord

SETTINGS = "settings.json"
RUNS = "runs"
# A run with 1 of these is finished. Any other one is tried again.
FINAL = ("ok", "no_document", "no_sections", "refused")


class OutputError(ValueError):
    """The output directory cannot be used: another setting, a damaged file, or a store that changed."""


@dataclass(frozen=True)
class Company:
    cd_cvm: int
    name: str
    cnpj: str
    id_doc: int
    version: int
    received: str
    reference_date: date
    filed_debt: Decimal  # loans and debentures of the balance sheet, with leases for some companies


class Store:
    """The committed store: universe_round1.csv and pages/."""

    def __init__(self, directory: Path) -> None:
        self.directory, self.pages = Path(directory), Path(directory) / "pages"
        with open(self.directory / "universe_round1.csv", encoding="utf-8", newline="") as handle:
            rows = list(csv.DictReader(handle))
        self.companies = {
            int(row["cd_cvm"]): Company(
                cd_cvm=int(row["cd_cvm"]), name=row["name"], cnpj="".join(filter(str.isdigit, row["cnpj"])),
                id_doc=int(row["id_doc"]), version=int(row["version"]), received=row["received"],
                reference_date=date.fromisoformat(row["reference_date"]), filed_debt=Decimal(row["debt_brl"]),
            ) for row in rows
        }
        self.index = read_index(self.pages)

    def problem(self, cd_cvm: int) -> str | None:
        """Why the stored pages of a company cannot be used. None for a good file, also when it has no page."""
        path = pages_path(self.pages, cd_cvm)
        if not path.is_file():
            return f"no file {path}"
        if problems := check_file(path):
            return "; ".join(problems)
        company = self.companies[cd_cvm]
        filings = {(record["id_doc"], record["version"], record["received"]) for record in read_pages(path)}
        if filings - {(company.id_doc, company.version, company.received)}:
            return f"{path} holds another filing than the universe"
        return None

    def page_records(self, cd_cvm: int) -> list[dict]:
        return [] if self.problem(cd_cvm) else read_pages(pages_path(self.pages, cd_cvm))

    def page_hashes(self, cd_cvm: int) -> dict[str, str]:
        return {str(record["page"]): record["text_sha256"] for record in self.page_records(cd_cvm)}


def write_text(path: Path, text: str) -> None:
    """Write a file so that a crash leaves the old one or the new one, never a part."""
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + ".part")
    with open(part, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(text)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(part, path)


def write_json(path: Path, value: Any) -> None:
    write_text(path, json.dumps(value, ensure_ascii=False, indent=1) + "\n")


def read_json(path: Path) -> Any:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise OutputError(f"cannot read {path}: {error}") from error


def run_path(out: Path, cd_cvm: int) -> Path:
    return out / RUNS / f"{cd_cvm}.json"


def read_runs(out: Path) -> dict[int, dict]:
    runs = {int(path.stem): read_json(path) for path in (out / RUNS).glob("*.json")}
    return dict(sorted(runs.items()))


def replies(run: dict) -> list[Extraction]:
    """The answers of a run in order: the first one, then the retry when it gave one."""
    return [Extraction.model_validate(call["value"]) for call in run["calls"]
            if call["method"] == "extract" and call["value"] is not None]


def cost(run: dict) -> Decimal:
    return sum((Decimal(call["cost_usd"]) for call in run["calls"]), Decimal(0))


def check_run(run: dict, company: Company, store: Store, answers: list[Extraction] | None = None) -> CheckResult:
    """Check the saved answers against the text layer of the store, whatever the reader was."""
    return check(
        replies(run) if answers is None else answers, read_text(company.cd_cvm, store.pages), run_id=run["run_id"],
        reference_date=company.reference_date, reader=run["reader"], filed_debt=company.filed_debt,
    )


def _status(run: dict) -> str:
    return run["status"] if run["status"] in FINAL else "failed"  # "running" is a run that was killed


def _lines(records: Iterable[Record]) -> str:
    return "".join(record.model_dump_json() + "\n" for record in records)


def _page_lines(records: Iterable[PageRecord]) -> str:
    return "".join(record.model_dump_json(exclude={"text", "located_by"}) + "\n" for record in records)


def _dollars(amount: Decimal) -> str:
    return format(amount.quantize(Decimal("0.000001")), "f")


def build_outputs(out: Path, store: Store) -> dict:
    """Write every output file from the saved runs, and return the report."""
    out = Path(out)
    records: dict[str, list[Record]] = {table: [] for table in CONTRACTS}
    dropped, companies = [], []
    for cd_cvm, run in read_runs(out).items():
        company = store.companies.get(cd_cvm)
        if company is None:
            raise OutputError(f"company {cd_cvm} of {out / RUNS} is not in the universe of {store.directory}")
        if run["id_doc"] != company.id_doc or run["pages"] != store.page_hashes(cd_cvm):
            raise OutputError(f"company {cd_cvm}: the page store changed after the run. Use the old store or a new directory")
        status, error, result = _status(run), run["error"], CheckResult()
        if status == "ok":
            try:
                result = check_run(run, company, store)
            except Exception as exc:  # a fault of the check: the replies are saved, so --recheck can repair it
                status, error = "failed", f"the check failed: {type(exc).__name__}: {exc}"[:500]
        has_document = status != "no_document"
        records["company"].append(CompanyRecord(cd_cvm=cd_cvm, name=company.name, cnpj=company.cnpj or None))
        if has_document:
            records["document"].append(DocumentRecord(
                id_doc=company.id_doc, cd_cvm=cd_cvm, version=company.version, received=company.received, doc_type="DFP",
                reference_date=company.reference_date,
            ))
            records["page"] += [
                PageRecord(text_length=len(page["text"]), **{
                    name: page[name] for name in ("cd_cvm", "id_doc", "version", "received", "page", "text_sha256")
                }) for page in store.page_records(cd_cvm)
            ]
        records["extraction_run"].append(RunRecord(
            run_id=run["run_id"], cd_cvm=cd_cvm, id_doc=company.id_doc if has_document else None, model=run["model"],
            reader=run["reader"], prompt_version=run["prompt_version"], started_at=run["started_at"], status=status,
            cost_usd=Decimal(_dollars(cost(run))),
        ))
        for table in FACT_TABLES:
            records[table] += result.records[table]
        dropped += [{
            "cd_cvm": cd_cvm, "run_id": run["run_id"], "table": drop.table, "attempt": drop.attempt, "index": drop.index,
            "reason": drop.reason, "detail": drop.detail, "item": drop.item,
        } for drop in result.drops]
        companies.append(_company_report(out, company, run, status, error, result, store))

    records["document"].sort(key=lambda record: record.id_doc)
    records["page"].sort(key=lambda record: (record.id_doc, record.page))
    for table in FACT_TABLES:
        records[table].sort(key=lambda record: (record.cd_cvm, record.page, record.key()))
    for table, rows in records.items():
        write_text(out / f"{table}.jsonl", (_page_lines if table == "page" else _lines)(rows))
    write_json(out / "dropped.json", dropped)
    report = {
        "settings": read_json(out / SETTINGS), "check_version": CHECK_VERSION,
        "total": {
            "companies": len(companies), "status": dict(sorted(Counter(one["status"] for one in companies).items())),
            "kept": {table: len(records[table]) for table in FACT_TABLES},
            "dropped": sum(sum(counts.values()) for one in companies for counts in one["dropped"].values()),
            "cost_usd": _dollars(sum((Decimal(one["cost_usd"]) + Decimal(one["earlier_cost_usd"]) for one in companies), Decimal(0))),
        },
        "companies": companies,
    }
    write_json(out / "report.json", report)
    return report


def _company_report(out: Path, company: Company, run: dict, status: str, error: str | None, result: CheckResult,
                    store: Store) -> dict:
    earlier = [read_json(path) for path in sorted((out / RUNS / "previous").glob(f"{company.cd_cvm}-*.json"))]
    amounts = [record.amount_brl for record in result.records["debt_line"] if record.amount_brl is not None]
    index_row = store.index.get(company.cd_cvm) or {}
    return {
        "cd_cvm": company.cd_cvm, "name": company.name, "status": status, "error": error,
        "retry_error": run["retry_error"],
        "kept": {table: len(result.records[table]) for table in FACT_TABLES},
        "dropped": {
            "first_reply": count_by_reason(drop for drop in result.drops if drop.attempt == 1),
            "retry": count_by_reason(drop for drop in result.drops if drop.attempt > 1),
        },
        "repeated_in_retry": result.repeated,
        "warnings": dict(sorted(Counter(code for code, _ in result.warnings).items())),
        "warning_details": [f"{code}: {detail}" for code, detail in result.warnings],
        "inferred_unit_factor": result.inferred_factor,
        "debt_lines_brl": format(sum(amounts, Decimal(0)).normalize(), "f"),
        "filed_debt_brl": format(company.filed_debt, "f"),
        "calls": len(run["calls"]), "cost_usd": _dollars(cost(run)),
        "earlier_runs": len(earlier), "earlier_cost_usd": _dollars(sum(map(cost, earlier), Decimal(0))),
        "pages": len(run["pages"]),
        # The tables of these pages are pictures: their numbers are not in the text layer, so no item of them can pass.
        "picture_pages": [int(page) for page in (index_row.get("picture_pages") or "").split()],
    }
