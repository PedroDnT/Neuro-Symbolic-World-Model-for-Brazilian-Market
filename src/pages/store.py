"""The committed page store: store/pages/<cd_cvm>.jsonl and store/pages/index.csv.

Each line of a .jsonl file is 1 located page of the notes:

    cd_cvm, id_doc, version, received   the filing; the first 3 are JSON integers
    page                                page of the notes PDF, from 1 (not the printed number)
    located_by                          the rules of src/pages/locate.py that kept the page
    text                                the text layer exactly as PDFium gives it
    text_sha256                         SHA-256 of the UTF-8 bytes of `text`

A company with no page has an empty .jsonl file, so there is always 1 file per company and
every line is a page. index.csv has 1 row per company with its status, and a reason for
each status that is not "ok":

    ok               the file has at least 1 page
    no_located_page  the notes have text, but no page meets the rule
    no_text          the notes PDF has no text layer
    no_notes_pdf     the package holds no notes PDF in group 412
    download_failed  the document server did not deliver the package; a later run asks again

`picture_pages` of index.csv holds the numbers, separated by spaces, of the stored pages whose
tables are pictures (rule: src/pages/pictures.py). The text of these pages lacks the numbers.
"""
from __future__ import annotations

import csv
import hashlib
import json
from pathlib import Path

PAGE_FIELDS = {
    "cd_cvm": int, "id_doc": int, "version": int, "received": str, "page": int, "located_by": list, "text": str,
    "text_sha256": str,
}
INDEX_FIELDS = [
    "cd_cvm", "name", "id_doc", "version", "received", "status", "reason", "chosen_by", "notes_files", "notes_sha256",
    "pages_total", "pages_without_text", "pages_located", "picture_pages",
]
STATUSES = {"ok", "no_located_page", "no_text", "no_notes_pdf", "download_failed"}
INDEX_NAME = "index.csv"


def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def pages_path(directory: Path, cd_cvm: int) -> Path:
    return directory / f"{cd_cvm}.jsonl"


def write_pages(directory: Path, cd_cvm: int, records: list[dict]) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps(record, ensure_ascii=False) + "\n" for record in records]
    pages_path(directory, cd_cvm).write_text("".join(lines), encoding="utf-8", newline="\n")


def read_pages(path: Path) -> list[dict]:
    with open(path, encoding="utf-8", newline="\n") as handle:
        return [json.loads(line) for line in handle]


def write_index(directory: Path, rows: list[dict]) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    with open(directory / INDEX_NAME, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, INDEX_FIELDS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def read_index(directory: Path) -> dict[int, dict]:
    """The index rows by CVM code. Every value is a string. Empty when there is no index."""
    path = directory / INDEX_NAME
    if not path.exists():
        return {}
    with open(path, encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    index = {int(row["cd_cvm"]): row for row in rows}
    if len(index) != len(rows):
        raise ValueError(f"{path} has 2 rows for 1 company")
    return index
