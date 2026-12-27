"""Relations that CVM publishes as tables: subsidiaries and auditors (FRE 2026) and audit opinions (DFP 2025).

    python -m src.linked.cvm_tables store/linked/cvm --cache DIR     write the JSONL files and counts.json
    python -m src.linked.cvm_tables --check store/linked/cvm         exit 1 and print each problem

DIR holds the 2 ZIP files of CVM under their own names; one that is missing is downloaded. Every row of the 3 source
files is loaded, repeated or refused, and counts.json has the number of each with the reason:

- Refused: a row with another number of fields than the header, a row of an old version of a form, a row that breaks
  its contract (the CNPJ of zeros of a foreign subsidiary, a company that holds itself), an auditor with no valid CNPJ
  (it can be a person: neither the name nor the CPF is written), and a statement that is not an auditor's report.
- Repeated: a row that says the same as a row before it of the same form; the first is kept. When 2 rows give the same
  key other values, no rule tells which is right, so all of them are refused.
- CVM cuts the text of an opinion into parts of about 8,000 characters, 1 row each, and repeats the type of the
  opinion on each part. The row of part 1 is the opinion; the next parts are repeated rows. The text is not stored.

The type of an opinion is stored as CVM prints it, and the text can say something else. 2 known cases of 2025 with the
type Negativa de Opinião: the report of FASA gives a clean opinion on the balance sheet, and no opinion only on the
results and the cash flows; the text in the auditor's row of Cobrasma is a declaration of the directors.

A CNPJ is written as printed, also the one of a branch. The name of a company that files is the one of the CVM index.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import re
import sys
import tempfile
import zipfile
from collections import Counter
from pathlib import Path
from typing import Any, Optional

import requests
from pydantic import ValidationError

from src.data_ingestion.download import CVM_BASE, ROOT
from src.linked.build import build
from src.linked.load import CVM_SOURCE
from src.linked.records import CONTRACTS, Record, check_cnpj
from src.warehouse.load import LoadError

READER = {"reader": "cvm_tables", "reader_version": "1"}
HEADERS = {"User-Agent": "research-client/1.0"}
FRE, DFP = "fre_cia_aberta_2026.zip", "dfp_cia_aberta_2025.zip"
URLS = {FRE: f"{CVM_BASE}/DOC/FRE/DADOS/{FRE}", DFP: f"{CVM_BASE}/DOC/DFP/DADOS/{DFP}"}
CONTROL = "fre_cia_aberta_participacao_sociedade_2026.csv"
AUDITOR = "fre_cia_aberta_auditor_2026.csv"
OPINION = "dfp_cia_aberta_parecer_2025.csv"
# Source file -> its ZIP file and the table that its rows go to.
FILES = {CONTROL: (FRE, "company_control"), AUDITOR: (FRE, "service"), OPINION: (DFP, "audit_opinion")}
TABLES = ("company", "provider", "document", "company_control", "service", "audit_opinion")
COUNTS_NAME = "counts.json"
AUDITOR_REPORT = "Relatório do Auditor Independente"
OPINIONS = {
    "Sem Ressalva": "unqualified", "Com Ressalva": "qualified", "Adverso": "adverse",
    "Negativa de Opinião": "disclaimer", "": "not_stated",
}


def fetch(cache: Path) -> None:
    """Download the ZIP files that are not in the cache. A failed request raises, and nothing is tried again."""
    cache.mkdir(parents=True, exist_ok=True)
    for name, url in URLS.items():
        if not (cache / name).exists():
            answer = requests.get(url, headers=HEADERS, timeout=600)
            answer.raise_for_status()
            part = cache / f"{name}.part"
            part.write_bytes(answer.content)
            part.replace(cache / name)


def read_table(cache: Path, archive: str, name: str) -> tuple[list[Optional[dict[str, str]]], str]:
    """The rows of a CSV file in a ZIP file, None for a malformed one, and the hash of the CSV file."""
    with zipfile.ZipFile(cache / archive) as files:
        data = files.read(name)
    # CVM writes no quoted field: a quotation mark is a part of the text.
    lines = csv.reader(io.StringIO(data.decode("latin1"), newline=""), delimiter=";", quoting=csv.QUOTE_NONE)
    header = next(lines)
    rows = [dict(zip(header, line)) if len(line) == len(header) else None for line in lines]
    return rows, hashlib.sha256(data).hexdigest()


class Index:
    """The filings of 1 ZIP file: every version of each form, with its document number and the CVM code."""

    def __init__(self, cache: Path, archive: str, doc_type: str):
        self.doc_type = doc_type
        self.filings: dict[tuple[str, str, str], dict[str, str]] = {}
        self.latest: dict[tuple[str, str], int] = {}
        for row in read_table(cache, archive, archive.replace(".zip", ".csv"))[0]:
            # The label cvm_enet is right only when ID_DOC is the sequential number of the document system.
            if row is None or not row["LINK_DOC"].endswith(f"NumeroSequencialDocumento={row['ID_DOC']}"):
                raise ValueError(f"{archive}: an index row is malformed, or its link has another document number")
            form = (row["CNPJ_CIA"], row["DT_REFER"])
            self.filings[(*form, row["VERSAO"])] = row
            self.latest[form] = max(self.latest.get(form, 0), int(row["VERSAO"]))

    def find(self, cnpj: str, date: str, version: str) -> tuple[Optional[dict[str, str]], Optional[str]]:
        """The filing of a row and no fault, or None and the fault."""
        filing = self.filings.get((cnpj, date, version))
        if filing is None:
            return None, "form_not_in_index"
        return (filing, None) if int(version) == self.latest[cnpj, date] else (None, "old_version")

    def document(self, filing: dict[str, str]) -> dict[str, Any]:
        return {
            "source": CVM_SOURCE, "source_id": filing["ID_DOC"], "version": int(filing["VERSAO"]),
            "doc_type": self.doc_type, "company_cnpj": filing["CNPJ_CIA"], "reference_date": filing["DT_REFER"],
            "received": filing["DT_RECEB"], "url": filing["LINK_DOC"],
        }


class Tally:
    """What became of each row of 1 source file."""

    def __init__(self, name: str, rows: list, sha256: str):
        self.name, self.rows, self.sha256 = name, len(rows), sha256
        self.refused: Counter[str] = Counter({"malformed_row": rows.count(None)})
        self.repeated: Counter[str] = Counter()
        self.accepted: list[tuple[Record, dict[str, str]]] = []  # with the filing of the row

    def accept(self, row: dict[str, Any], filing: dict[str, str]) -> None:
        evidence = {
            "source": CVM_SOURCE, "source_id": filing["ID_DOC"], "version": int(filing["VERSAO"]),
            "source_file": self.name, **READER,
        }
        try:
            self.accepted.append((CONTRACTS[FILES[self.name][1]].model_validate(row | evidence), filing))
        except ValidationError as error:
            fault = error.errors()[0]
            self.refused[": ".join([*map(str, fault["loc"]), fault["type"]])] += 1

    def settle(self) -> None:
        """Leave 1 record for each key."""
        groups: dict[tuple, list] = {}
        for item in self.accepted:
            row = item[0].row()
            groups.setdefault(tuple(row[column] for column in item[0].key), []).append(item)
        self.accepted = []
        for items in groups.values():
            if any(record != items[0][0] for record, _ in items):
                self.refused["same_key_other_values"] += len(items)
            else:
                self.accepted.append(items[0])
                self.repeated["same_as_a_row_before"] += len(items) - 1

    def counts(self) -> dict[str, Any]:
        return {
            "archive": FILES[self.name][0], "sha256": self.sha256, "table": FILES[self.name][1], "rows": self.rows,
            "loaded": len(self.accepted), "repeated": dict(sorted((+self.repeated).items())),
            "refused": dict(sorted((+self.refused).items())),
        }


def read_control(cache: Path, index: Index) -> tuple[Tally, dict[str, str]]:
    """The subsidiaries, and the first printed name of each."""
    rows, sha256 = read_table(cache, FRE, CONTROL)
    tally, names = Tally(CONTROL, rows, sha256), {}
    for row in filter(None, rows):
        filing, fault = index.find(row["CNPJ_Companhia"], row["Data_Referencia"], row["Versao"])
        child, bad = check_cnpj(row["CNPJ"])
        if fault or bad:
            tally.refused[fault or f"child: {bad}"] += 1
            continue
        names.setdefault(child, row["Razao_Social"])
        stake = row["Participacao_Emissor"]
        tally.accept({
            "parent_cnpj": row["CNPJ_Companhia"], "child_cnpj": child, "reference_date": row["Data_Referencia"],
            "stake_percent": (stake.rstrip("0").rstrip(".") if "." in stake else stake) or None,
            "row_key": f"{row['ID_Documento']}|{child}",
        }, filing)
    tally.settle()
    return tally, names


def read_auditors(cache: Path, index: Index) -> tuple[Tally, dict[str, str]]:
    """The auditors, and the first printed name of each."""
    rows, sha256 = read_table(cache, FRE, AUDITOR)
    tally, names = Tally(AUDITOR, rows, sha256), {}
    for row in filter(None, rows):
        filing, fault = index.find(row["CNPJ_Companhia"], row["Data_Referencia"], row["Versao"])
        cnpj, bad = check_cnpj(row["CNPJ_Auditor"])
        if row["CPF_Auditor"].strip():
            bad = "cpf"
        if fault or bad:
            tally.refused[fault or f"auditor: {bad}"] += 1
            continue
        names.setdefault(cnpj, row["Auditor"])
        start = row["Data_Inicio_Prestacao_Servico"]
        tally.accept({
            "provider_cnpj": cnpj, "provider_name": None, "asset_code": None, "company_cnpj": row["CNPJ_Companhia"],
            "role": "auditor", "start_date": start or None, "end_date": row["Data_Fim_Contratacao"] or None,
            "reference_date": row["Data_Referencia"], "row_key": f"{row['ID_Documento']}|{cnpj}|{start}",
        }, filing)
    tally.settle()
    return tally, names


def read_opinions(cache: Path, index: Index) -> Tally:
    rows, sha256 = read_table(cache, DFP, OPINION)
    tally = Tally(OPINION, rows, sha256)
    first_parts: Counter[tuple[str, str]] = Counter()  # (document number, type of the opinion) -> opinions
    opinions: Counter[str] = Counter()  # document number -> opinions
    for row in filter(None, rows):
        filing, fault = index.find(row["CNPJ_CIA"], row["DT_REFER"], row["VERSAO"])
        printed = row["TP_RELAT_AUD"]
        if row["TP_PARECER_DECL"] != AUDITOR_REPORT:
            fault = "not_an_auditor_report"
        elif not fault and printed not in OPINIONS:
            fault = "unknown_opinion"
        elif not fault and row["NUM_ITEM_PARECER_DECL"] != "1":
            if first_parts[filing["ID_DOC"], printed]:
                tally.repeated["next_part_of_the_same_report"] += 1
                continue
            fault = "part_without_part_1"
        if fault:
            tally.refused[fault] += 1
            continue
        first_parts[filing["ID_DOC"], printed] += 1
        opinions[filing["ID_DOC"]] += 1
        tally.accept({
            "company_cnpj": row["CNPJ_CIA"], "reference_date": row["DT_REFER"], "auditor_cnpj": None,
            "auditor_name": None, "opinion": OPINIONS[printed], "opinion_as_printed": printed or None,
            "row_key": f"{check_cnpj(row['CNPJ_CIA'])[0]}|{row['DT_REFER']}|{row['VERSAO']}|1",
            "occurrence": opinions[filing["ID_DOC"]],
        }, filing)
    tally.settle()
    return tally


def read(cache: Path) -> dict[str, bytes]:
    """The content of each output file, from the ZIP files of the cache."""
    fre, dfp = Index(cache, FRE, "FRE"), Index(cache, DFP, "DFP")
    control, children = read_control(cache, fre)
    auditors, providers = read_auditors(cache, fre)
    opinions = read_opinions(cache, dfp)

    filers: dict[str, dict[str, Any]] = {}
    for index in (fre, dfp):
        for filing in index.filings.values():
            cnpj, code = check_cnpj(filing["CNPJ_CIA"])[0], int(filing["CD_CVM"])
            if filers.setdefault(cnpj, {"name": filing["DENOM_CIA"], "cd_cvm": code})["cd_cvm"] != code:
                raise ValueError(f"the company {cnpj} has 2 CVM codes")

    documents: dict[str, dict[str, Any]] = {}
    companies: dict[str, dict[str, Any]] = {}
    for index, tallies in ((fre, (control, auditors)), (dfp, (opinions,))):
        for tally in tallies:
            for record, filing in tally.accepted:
                documents[filing["ID_DOC"]] = index.document(filing)
                filer = check_cnpj(filing["CNPJ_CIA"])[0]
                for cnpj in (filer, getattr(record, "child_cnpj", filer)):
                    companies[cnpj] = {"cnpj": cnpj, **filers.get(cnpj, {"name": children.get(cnpj)})}
    served = {record.provider_cnpj for record, _ in auditors.accepted}
    entities = {
        "company": companies.values(),
        "provider": [{"cnpj": cnpj, "name": name} for cnpj, name in providers.items() if cnpj in served],
        "document": documents.values(),
    }
    records = {table: [CONTRACTS[table].model_validate(row) for row in rows] for table, rows in entities.items()}
    tallies = (control, auditors, opinions)
    records |= {FILES[tally.name][1]: [record for record, _ in tally.accepted] for tally in tallies}
    counts = {
        "sources": {
            name: {"url": url, "sha256": hashlib.sha256((cache / name).read_bytes()).hexdigest()}
            for name, url in URLS.items()
        },
        "files": {tally.name: tally.counts() for tally in tallies},
        "rows": {table: len(records[table]) for table in TABLES},
    }
    out = {f"{table}.jsonl": "".join(f"{row.model_dump_json()}\n" for row in records[table]) for table in TABLES}
    out[COUNTS_NAME] = json.dumps(counts, indent=1, ensure_ascii=False) + "\n"
    return {name: text.encode() for name, text in out.items()}


def check_counts(store: Path) -> list[str]:
    """The counts against the rules and against the committed rows."""
    counts, problems = json.loads((store / COUNTS_NAME).read_bytes()), []
    rows = {table: [json.loads(line) for line in (store / f"{table}.jsonl").open("rb")] for table in TABLES}
    if set(counts["files"]) != set(FILES) or set(counts["sources"]) != set(URLS):
        return [f"{COUNTS_NAME}: not the source files {', '.join([*FILES, *URLS])}"]
    for name, source in (counts["sources"] | counts["files"]).items():
        if not re.fullmatch(r"[0-9a-f]{64}", source["sha256"]):
            problems.append(f"{name}: no SHA-256 hash")
    for name, file in counts["files"].items():
        parts = [file["loaded"], *file["repeated"].values(), *file["refused"].values()]
        if sum(parts) != file["rows"] or min(parts) < 0:
            problems.append(f"{name}: loaded, repeated and refused give {sum(parts)} and not {file['rows']} rows")
        if not all(reason.strip() for reason in [*file["repeated"], *file["refused"]]):
            problems.append(f"{name}: a count has no reason")
        stored = sum(row["source_file"] == name for row in rows[FILES[name][1]])
        if stored != file["loaded"]:
            problems.append(f"{name}: {file['loaded']} rows loaded, but {stored} in {FILES[name][1]}.jsonl")
    if (found := {table: len(rows[table]) for table in TABLES}) != counts["rows"]:
        problems.append(f"{COUNTS_NAME}: rows {counts['rows']}, but the files have {found}")
    forms = Counter((row["doc_type"], row["company_cnpj"], row["reference_date"]) for row in rows["document"])
    problems += [f"2 versions of 1 form: {' '.join(form)}" for form, number in forms.items() if number > 1]
    return problems


def check_load(store: Path, joined: list[Path]) -> list[str]:
    """The committed rows load with the other directories: nothing refused or repeated in a fact, and no orphan."""
    with tempfile.TemporaryDirectory() as work:
        try:
            report = build([*joined, store], Path(work) / "check.duckdb", check=True)
        except LoadError as error:
            return [f"the rows do not load: {error}"]
    print(report)
    problems = [f"refused {r.table}: {r.where}: {r.reason}" for r in report.refusals if r.where.startswith(str(store))]
    problems += [f"{table}: {count} repeated" for table, count in report.repeated.items() if count
                 and table in {table for _, table in FILES.values()}]
    return problems + [f"{table}: set to null {dict(why)}" for table, why in report.nulled.items() if why]


def check_cache(store: Path, cache: Path) -> list[str]:
    """With the 2 ZIP files: they have the committed hashes, and reading them again gives the committed bytes."""
    if missing := [name for name in URLS if not (cache / name).exists()]:
        print(f"not proved: that the rows and counts are those of CVM ({', '.join(missing)} not in {cache})")
        return []
    return [f"{name}: not what the source files in {cache} give" for name, data in read(cache).items()
            if (store / name).read_bytes() != data]


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Read the CVM tables of subsidiaries, auditors and audit opinions.")
    parser.add_argument("store", type=Path, help="directory of the JSONL files and counts.json")
    parser.add_argument("--cache", type=Path, default=ROOT / ".cache" / "linked", help="directory of the ZIP files")
    parser.add_argument("--check", action="store_true", help="check the store and write nothing; no network")
    parser.add_argument("--joined", type=Path, nargs="*", default=[ROOT / "store" / "final" / "facts"],
                        help="directories that --check loads together with the store")
    args = parser.parse_args(argv)
    if args.check:
        problems = check_counts(args.store) + check_load(args.store, args.joined) + check_cache(args.store, args.cache)
        print("\n".join(problems) or f"{args.store}: ok")
        return 1 if problems else 0
    fetch(args.cache)
    files = read(args.cache)
    args.store.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        (args.store / name).write_bytes(data)
    print(files[COUNTS_NAME].decode(), end="")
    return 0


if __name__ == "__main__":
    sys.exit(main())
