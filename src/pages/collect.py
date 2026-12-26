"""Collect the notes of every company of store/universe_round1.csv into store/pages/.

Each step is cached (see cache.py), so a run that stops goes on where it stopped. The
server gets at most 3 requests at a time. A company that fails gets a status and a reason
in store/pages/index.csv; nothing is written in its place. When a download fails, the pages
that an earlier run stored for the same document stay as they are.

Run: python -m src.pages.collect
"""
from __future__ import annotations

import hashlib
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

from src.pages.cache import PAGES_DIR, UNIVERSE_CSV
from src.pages.locate import locate
from src.pages.packages import NoNotesPdf, download_package, notes_path, notes_pdf
from src.pages.pictures import picture_pages
from src.pages.store import read_index, text_hash, write_index, write_pages

MAX_REQUESTS = 3


def load_universe(path: Path = UNIVERSE_CSV) -> list[dict]:
    return pd.read_csv(path, dtype={"id_doc": str}).to_dict("records")


def company_pages(company: dict, package: Path) -> tuple[dict, list[dict]]:
    """The index values and the page records of 1 downloaded package."""
    cd_cvm, id_doc = int(company["cd_cvm"]), company["id_doc"]
    try:
        notes = notes_pdf(package, notes_path(cd_cvm, id_doc))
    except NoNotesPdf as exc:
        return {"status": "no_notes_pdf", "reason": str(exc), "pages_located": 0}, []
    located = locate(notes.pages, int(company["reference_date"][:4]))
    records = [
        {
            "cd_cvm": cd_cvm,
            "id_doc": int(id_doc),
            "version": int(company["version"]),
            "received": company["received"],
            "page": number,
            "located_by": hits,
            "text": notes.pages[number - 1],
            "text_sha256": text_hash(notes.pages[number - 1]),
        }
        for number, hits in located.items()
    ]
    without_text = sum(not text.strip() for text in notes.pages)
    status, reason = "ok", ""
    if without_text == len(notes.pages):
        status, reason = "no_text", "the notes PDF has no text layer"
    elif not records:
        status, reason = "no_located_page", "no page meets the rule of src/pages/locate.py"
    values = {
        "status": status,
        "reason": reason,
        "chosen_by": notes.chosen_by,
        "notes_files": " | ".join(notes.names),
        "notes_sha256": hashlib.sha256(notes.path.read_bytes()).hexdigest(),
        "pages_total": len(notes.pages),
        "pages_without_text": without_text,
        "pages_located": len(records),
        "picture_pages": " ".join(map(str, picture_pages(notes.path, {r["page"]: r["text"] for r in records}))),
    }
    return values, records


def _download(company: dict) -> Path | str:
    """The package, or the reason why it is not there."""
    try:
        return download_package(int(company["cd_cvm"]), company["id_doc"], company["link"])
    except (RuntimeError, zipfile.BadZipFile) as exc:
        return f"{exc} ({exc.__cause__})" if exc.__cause__ else str(exc)


def collect(universe: list[dict], directory: Path = PAGES_DIR) -> list[dict]:
    before = read_index(directory)
    with ThreadPoolExecutor(MAX_REQUESTS) as pool:
        packages = list(pool.map(_download, universe))
    rows = []
    for company, package in zip(universe, packages):
        cd_cvm = int(company["cd_cvm"])
        filing = {key: company[key] for key in ("cd_cvm", "name", "id_doc", "version", "received")}
        if isinstance(package, Path):
            values, records = company_pages(company, package)
        else:
            old = before.get(cd_cvm)
            if old and old["id_doc"] == company["id_doc"] and old["status"] != "download_failed":
                rows.append(old)
                continue
            values, records = {"status": "download_failed", "reason": package, "pages_located": 0}, []
        write_pages(directory, cd_cvm, records)
        rows.append(filing | values)
    write_index(directory, rows)
    return rows


def main() -> None:
    for row in collect(load_universe()):
        print(f"{row['cd_cvm']:>6} {row['status']:15s} {row['pages_located']:>3} of {row.get('pages_total', '-'):>3} pages  {row['name']}")
        if row["reason"]:
            print(f"       {row['reason']}")


if __name__ == "__main__":
    main()
