"""Read the facts of the trustee reports and write them for the linked store.

    python -m src.trustee.read store/trustee --keys FILE_OR_all --out DIR [--part development]

FILE has 1 report on each line, <protocol>_<version>; words after a tab are ignored. --part takes only the reports of
that part of split.csv. Each report is read by the reader of its trustee (trustees.csv). A report with another layout
gives no fact: only a covenant and a rating row with the state unknown_layout, about the issuer.

DIR gets 1 JSONL file for each table, in the format of src/linked/records.py. The issuer is the company of
register.csv, never a CNPJ of the text. The command stops, and writes nothing, when a page file is missing, a quote is
not on its page or a row breaks its contract.

Two contracts are narrower than the reports: the store takes no asset code of more than 10 characters (a commercial
note has 11) and no instrument without a code. RULES.md of the gold set asks for these rows, so they are written and
counted here, and src/linked refuses and counts them.

2 reports can speak of the same asset code. Both keep their covenant and rating rows, because the key of a fact has the
document. The instrument and the service are 1 row in the store, with the evidence of the first report that is loaded;
the files here have the row of each report.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from decimal import Decimal
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from src.linked.records import CONTRACTS, check_cnpj
from src.pages.store import read_pages, text_hash
from src.trustee.readers import READERS
from src.trustee.readers.common import UnknownLayout, covenant, rating
from src.trustee.register import REGISTER_NAME, REPORT_TYPE, SPLIT_NAME, TRUSTEES_NAME, key, read_csv

SOURCE = "cvm_ipe"
VERSION = "1"
TABLES = ("company", "provider", "document", "page", "instrument", "service", "covenant_test", "rating_claim")
Tables = dict[str, list[dict[str, Any]]]


class ReadError(Exception):
    """A row that must not be written, or an input that is missing."""


def choose(store: Path, keys: str, part: str | None) -> list[str]:
    """The keys to read, sorted."""
    split = {key(row): row["part"] for row in read_csv(store / SPLIT_NAME)}
    if keys == "all":
        chosen = list(split)
    else:
        lines = Path(keys).read_text(encoding="utf-8").splitlines()
        chosen = [line.split("\t")[0].strip() for line in lines if line.strip()]
    if len(set(chosen)) != len(chosen) or not set(chosen) <= set(split):
        raise ReadError(f"a key is repeated or not in {SPLIT_NAME}")
    return sorted(one for one in chosen if part in (None, split[one]))


def read_reports(store: Path, keys: list[str]) -> tuple[Tables, dict[str, str]]:
    """The rows of each table, and the reason for each report with an unknown layout."""
    register = {key(row): row for row in read_csv(store / REGISTER_NAME)}
    trustees = {key(row): row for row in read_csv(store / TRUSTEES_NAME)}
    tables: Tables = {table: [] for table in TABLES}
    unknown: dict[str, str] = {}
    for one in keys:
        path = store / "pages" / f"{one}.jsonl"
        if not path.exists():
            raise ReadError(f"{path} is missing")
        reason = _read_report(tables, register[one], trustees[one], read_pages(path))
        if reason:
            unknown[one] = reason
    for table in ("company", "provider"):
        tables[table] = list({json.dumps(row): row for row in tables[table]}.values())
    return tables, unknown


def _read_report(tables: Tables, filing: dict, trustee: dict, pages: list[dict]) -> str | None:
    """Add the rows of 1 file. Gives the reason when its layout is unknown."""
    issuer, fault = check_cnpj(filing["cnpj"])
    if fault:
        raise ReadError(f"{key(filing)}: the CNPJ of the register: {fault}")
    texts = {page["page"]: page["text"] for page in pages}
    if any(text_hash(page["text"]) != page["text_sha256"] for page in pages):
        raise ReadError(f"{key(filing)}: the text of a page has another hash")
    reason = None
    try:
        if trustee["trustee"] not in READERS:
            raise UnknownLayout(f"no reader for {trustee['trustee']}")
        year, rows = READERS[trustee["trustee"]](sorted(texts.items()))
        closing = f"{year}-12-31"
    except UnknownLayout as error:
        reason, closing = str(error), None
        rows = [covenant(None, "unknown_layout"), rating(None, "unknown_layout")]

    document = {"source": SOURCE, "source_id": filing["protocol"], "version": int(filing["version"])}
    name = {"reader": "trustee_" + READERS[trustee["trustee"]].__module__.rsplit(".", 1)[1]
            if trustee["trustee"] in READERS else "trustee_none", "reader_version": VERSION}
    provider = {"cnpj": trustee.get("trustee_cnpj") or None, "name": trustee["trustee"]}
    tables["company"].append({"cnpj": issuer, "name": filing["company"], "cd_cvm": int(filing["cd_cvm"])})
    tables["document"].append({
        **document, "doc_type": REPORT_TYPE, "company_cnpj": issuer, "reference_date": closing,
        "received": filing["delivered"], "url": filing["link"], "file_sha256": pages[0]["pdf_sha256"],
    })
    cited, seen = set(), Counter()
    for table, fields in rows:
        row = {**fields, **document, **name}
        if table == "instrument":
            row["issuer_cnpj"] = issuer
        else:
            row["company_cnpj"] = None if row["asset_code"] else issuer
        if table == "service":
            tables["provider"].append(provider)
            row |= {"provider_cnpj": provider["cnpj"], "provider_name": provider["name"], "role": "trustee",
                    "start_date": None, "end_date": None, "reference_date": closing}
        if table == "rating_claim":
            row["agency_cnpj"] = None
            if row["agency_name"]:
                tables["provider"].append({"cnpj": None, "name": row["agency_name"]})
        if table in ("covenant_test", "rating_claim"):
            same = tuple(row.get(field) for field in (
                "asset_code", "metric_as_written", "period_end", "index_owner", "agency_name", "rating_date"))
            seen[table, same] += 1
            row["occurrence"] = seen[table, same]
        if "quote" in row:
            if row["quote"] not in " ".join(texts[row["page"]].split()):
                raise ReadError(f"{key(filing)}: not on page {row['page']}: {row['quote']!r}")
            cited.add(row["page"])
        tables[table].append(row)
    tables["page"] += [
        {**document, "page": page, "text_sha256": text_hash(texts[page]), "text_length": len(texts[page])}
        for page in sorted(cited)
    ]
    return reason


def refused(tables: Tables) -> Counter[str]:
    """How many rows the store will refuse for their asset code. Any other fault of a row stops the command."""
    counts: Counter[str] = Counter()
    for table, rows in tables.items():
        for row in rows:
            try:
                CONTRACTS[table].model_validate(json.loads(json.dumps(row), parse_float=Decimal))
            except ValidationError as error:
                fault = error.errors()[0]
                if fault["loc"] != ("asset_code",):
                    raise ReadError(f"{table}: {fault['loc']} {fault['type']}: {row}") from error
                counts[table] += 1
    return counts


def write(tables: Tables, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    for table, rows in tables.items():
        lines = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
        (out / f"{table}.jsonl").write_text(lines, encoding="utf-8", newline="\n")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Read the facts of the trustee reports.")
    parser.add_argument("store", type=Path, help="the directory of src/trustee, with register.csv and pages/")
    parser.add_argument("--keys", default="all", help="a file with 1 key on each line, or all")
    parser.add_argument("--part", choices=["development", "gold"], help="only the reports of this part of split.csv")
    parser.add_argument("--out", type=Path, required=True, help="directory for the JSONL files")
    args = parser.parse_args(argv)
    try:
        keys = choose(args.store, args.keys, args.part)
        tables, unknown = read_reports(args.store, keys)
        too_long = refused(tables)
    except ReadError as error:
        print(f"nothing written: {error}", file=sys.stderr)
        return 1
    write(tables, args.out)
    print(f"{len(keys)} reports, {len(unknown)} with an unknown layout")
    for one, reason in unknown.items():
        print(f"  {one}: {reason}")
    for table, rows in tables.items():
        states = Counter(row["state"] for row in rows if "state" in row)
        more = " (" + ", ".join(f"{state} {count}" for state, count in sorted(states.items())) + ")" if states else ""
        note = f", {too_long[table]} that the store refuses for the asset code" if too_long[table] else ""
        print(f"{table}: {len(rows)}{more}{note}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
