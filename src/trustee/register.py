"""The list of the trustee annual reports of the round-1 companies, the trustee of each, and the fixed split.

list    register.csv has 1 row per report of the open document register of CVM. Its key is
        `protocol` and `version`, as CVM gives them.
split   After the fetch: trustees.csv names the trustee of each report that has text: the one with
        the most mentions, or "other" when no known trustee is named or 2 have the same count.
        split.csv puts each of these reports in development or gold, by the SHA-256 of its key.
        A trustee with 2 or more reports has at least 1 in each part. Gold is a third of the
        reports, and at least 15. A split that exists is never written again.

Run: python -m src.trustee.register list <ipe_cia_aberta_YYYY.zip> store/trustee [--universe store/universe_round1.csv]
     python -m src.trustee.register split store/trustee
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import re
import sys
import zipfile
from pathlib import Path

from src.pages.store import read_pages

REPORT_TYPE = "Relatório de Agente Fiduciário"
REGISTER_NAME = "register.csv"
FIELDS = ["company", "cd_cvm", "cnpj", "protocol", "version", "subject", "delivered", "link", "source_sha256"]
TRUSTEES = {
    "Pentágono": r"pent[áa]gono",
    "Oliveira Trust": r"oliveira\s*trust",
    "Vórtx": r"v[óo]rtx",
    "Pavarini": r"pavarini",
    "Trustee DTVM": r"\btrustee\s+(?:dtvm|distribuidora)|planner\s+trustee",
    "GDC": r"\bgdc\b",
    "Oslo": r"\boslo\b",
}
TRUSTEES_NAME = "trustees.csv"
TRUSTEE_FIELDS = ["protocol", "version", "company", "trustee", "mentions", "first_page"]
SPLIT_NAME = "split.csv"
SPLIT_FIELDS = ["protocol", "version", "trustee", "part", "key_sha256"]
MIN_GOLD = 15


def key(row: dict) -> str:
    """The name of a report in the store: <protocol>_<version>."""
    return f"{row['protocol']}_{row['version']}"


def read_csv(path: Path) -> list[dict]:
    """The rows of a csv file, every value a string."""
    with open(path, encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, fields: list[str], rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def reports(archive_path: Path, universe_csv: Path) -> list[dict]:
    """The reports of the companies of the universe, in the order of the universe and then of the protocol."""
    rank = {int(row["cd_cvm"]): number for number, row in enumerate(read_csv(universe_csv))}
    source = hashlib.sha256(archive_path.read_bytes()).hexdigest()
    with zipfile.ZipFile(archive_path) as archive:
        (name,) = [name for name in archive.namelist() if name.endswith(".csv")]
        text = archive.read(name).decode("cp1252")
    rows = [
        {
            "company": row["Nome_Companhia"], "cd_cvm": int(row["Codigo_CVM"]), "cnpj": row["CNPJ_Companhia"],
            "protocol": row["Protocolo_Entrega"], "version": int(row["Versao"]), "subject": row["Assunto"],
            "delivered": row["Data_Entrega"], "link": row["Link_Download"], "source_sha256": source,
        }
        for row in csv.DictReader(io.StringIO(text), delimiter=";", quoting=csv.QUOTE_NONE)
        if row["Tipo"] == REPORT_TYPE and int(row["Codigo_CVM"]) in rank
    ]
    if not rows:
        raise ValueError(f"no {REPORT_TYPE!r} of the universe in {archive_path}")
    if len({key(row) for row in rows}) != len(rows):
        raise ValueError(f"2 reports with the same protocol and version in {archive_path}")
    return sorted(rows, key=lambda row: (rank[row["cd_cvm"]], row["protocol"], row["version"]))


def name_trustee(pages: list[dict]) -> tuple[str, int, int | str]:
    """The trustee with the most mentions in the text, the count, and the first page that names it."""
    counts = {
        name: [len(re.findall(pattern, page["text"], re.I)) for page in pages] for name, pattern in TRUSTEES.items()
    }
    most = max(map(sum, counts.values()))
    winners = [name for name, found in counts.items() if sum(found) == most]
    if len(winners) != 1:  # also when no trustee is named: all have 0
        return "other", 0, ""
    first = next(page["page"] for page, found in zip(pages, counts[winners[0]]) if found)
    return winners[0], most, first


def trustees(directory: Path) -> list[dict]:
    """1 row per report that has stored text, in the order of the register."""
    rows = []
    for row in read_csv(directory / REGISTER_NAME):
        path = directory / "pages" / f"{key(row)}.jsonl"
        pages = read_pages(path) if path.exists() else []
        if any(page["state"] == "ok" for page in pages):
            name, mentions, first = name_trustee(pages)
            rows.append({
                "protocol": row["protocol"], "version": row["version"], "company": row["company"], "trustee": name,
                "mentions": mentions, "first_page": first,
            })
    return rows


def split(rows: list[dict], minimum: int = MIN_GOLD) -> list[dict]:
    """The part of each report. Raise when the reports are too few for the gold part."""
    ordered = sorted(
        ({**row, "key_sha256": hashlib.sha256(key(row).encode()).hexdigest()} for row in rows),
        key=lambda row: row["key_sha256"],
    )
    groups: dict[str, list[str]] = {}
    for row in ordered:
        groups.setdefault(row["trustee"], []).append(key(row))
    pairs = [keys for keys in groups.values() if len(keys) > 1]
    gold, development = {keys[0] for keys in pairs}, {keys[-1] for keys in pairs}
    target = max(minimum, len(rows) // 3)
    for row in ordered:
        if len(gold) < target and key(row) not in development:
            gold.add(key(row))
    if len(gold) < minimum:
        raise ValueError(f"only {len(gold)} of {len(rows)} reports can be gold, and {minimum} are necessary")
    return [
        {field: row[field] for field in ("protocol", "version", "trustee", "key_sha256")}
        | {"part": "gold" if key(row) in gold else "development"}
        for row in ordered
    ]


def write_split(directory: Path) -> None:
    if (directory / SPLIT_NAME).exists():
        raise FileExistsError(f"the split is fixed: {directory / SPLIT_NAME}")
    rows = trustees(directory)
    write_csv(directory / TRUSTEES_NAME, TRUSTEE_FIELDS, rows)
    parts = split(rows)
    write_csv(directory / SPLIT_NAME, SPLIT_FIELDS, parts)
    for name in sorted({row["trustee"] for row in parts}):
        own = [row["part"] for row in parts if row["trustee"] == name]
        print(f"{name}: {len(own)} reports, {own.count('gold')} gold")
    print(f"ok: {len(parts)} reports, {sum(row['part'] == 'gold' for row in parts)} gold")


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="The list of trustee annual reports, their trustees and the split.")
    commands = parser.add_subparsers(dest="command", required=True)
    listing = commands.add_parser("list")
    listing.add_argument("archive", type=Path)
    listing.add_argument("directory", type=Path)
    listing.add_argument("--universe", type=Path, default=Path("store/universe_round1.csv"))
    commands.add_parser("split").add_argument("directory", type=Path)
    options = parser.parse_args(arguments)
    if options.command == "split":
        write_split(options.directory)
        return 0
    rows = reports(options.archive, options.universe)
    write_csv(options.directory / REGISTER_NAME, FIELDS, rows)
    print(f"ok: {len(rows)} reports of {len({row['cd_cvm'] for row in rows})} companies")
    return 0


if __name__ == "__main__":
    sys.exit(main())
