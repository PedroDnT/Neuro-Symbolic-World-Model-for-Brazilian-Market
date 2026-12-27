"""The slow, polite download queue of the trustee annual reports.

1 request at a time, with a wait between requests, an honest client name and no way around a
block. HTTP 403, 429 or 503, or a challenge page, is a block: the run stops at once, and a new
run may start only 30 minutes later. attempts.csv keeps 1 row per request, with its state:

    fetched   a PDF with text; pages/<protocol>_<version>.jsonl holds the text of each page
    no_text   a PDF, but no page has a text layer; its pages are stored with that state
    not_pdf   the server sent something else (an HTML page, or a PDF that does not open)
    blocked   the server refused; this is about the host, not about the report
    failed    no usable answer (connection error or another HTTP status); the run raises

A report with no row is not_tried. A later run asks again for all but fetched and no_text.
The PDFs are in .cache/trustee/ (or in the directory TRUSTEE_CACHE) and are not committed.

Run: python -m src.trustee.fetch store/trustee [--wait 60] [--limit N]
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

import requests

from src.data_ingestion.download import ROOT
from src.extraction.sources import _pdf_pages
from src.pages.store import text_hash
from src.protocol import data_fetch_error
from src.trustee.register import REGISTER_NAME, key, read_csv

MODULE = "src/trustee/fetch.py"
HOSTS = {"www.rad.cvm.gov.br"}
HEADERS = {"User-Agent": "research-client/1.0"}
TIMEOUT = 300
PAUSE = timedelta(minutes=30)
BLOCK_STATUSES = {403, 429, 503}
# The normal pages of the server also load a script of Cloudflare, so only the title of a challenge page counts.
CHALLENGE = re.compile(rb"<title>\s*(Attention Required!|Just a moment|Access denied)", re.I)
ATTEMPTS_NAME = "attempts.csv"
ATTEMPT_FIELDS = [
    "protocol", "version", "time", "http_status", "bytes", "first_bytes", "state", "pdf_sha256", "pages_total",
    "pages_without_text",
]
DONE = {"fetched", "no_text"}
STATES = DONE | {"not_pdf", "blocked", "failed", "not_tried"}


def now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def read_attempts(directory: Path) -> list[dict]:
    path = directory / ATTEMPTS_NAME
    return read_csv(path) if path.exists() else []


def report_states(register: list[dict], attempts: list[dict]) -> dict[str, str]:
    """The state of each report: that of its last attempt, or not_tried."""
    last = {key(row): row["state"] for row in attempts}
    return {key(row): last.get(key(row), "not_tried") for row in register}


def queue(register: list[dict], attempts: list[dict]) -> list[dict]:
    """The reports to ask for: the least tried first, then 1 report of each company, then the next round."""
    states = report_states(register, attempts)
    tried = [key(row) for row in attempts]
    seen: dict[str, int] = {}
    ordered = []
    for position, row in enumerate(register):
        turn = seen[row["cd_cvm"]] = seen.get(row["cd_cvm"], 0) + 1
        if states[key(row)] not in DONE:
            ordered.append((tried.count(key(row)), turn, position, row))
    return [item[-1] for item in sorted(ordered, key=lambda item: item[:3])]


def page_records(report: dict, data: bytes) -> list[dict]:
    """1 record per page of the PDF, from page 1. No record when PDFium cannot open the file."""
    pdf_hash = hashlib.sha256(data).hexdigest()
    return [
        {
            "cd_cvm": int(report["cd_cvm"]), "protocol": report["protocol"], "version": int(report["version"]),
            "pdf_sha256": pdf_hash, "page": number, "state": "ok" if text.strip() else "no_text", "text": text,
            "text_sha256": text_hash(text),
        }
        for number, text in enumerate(_pdf_pages(data), start=1)
    ]


def ask(report: dict) -> tuple[dict, bytes, Exception | None]:
    """Send 1 request. Return the attempt, the body, and the error when there is no usable answer."""
    address = urlsplit(report["link"])
    if address.hostname not in HOSTS:
        raise ValueError(f"not an address of the document server: {report['link']}")
    attempt = dict.fromkeys(ATTEMPT_FIELDS, "") | {
        "protocol": report["protocol"], "version": report["version"], "time": now().isoformat(), "state": "failed",
    }
    try:
        reply = requests.get(report["link"], headers=HEADERS, timeout=TIMEOUT, allow_redirects=False)
    except requests.RequestException as exc:
        return attempt, b"", exc
    body = reply.content
    first = body.lstrip()[:16].split(b"\n")[0].decode("ascii", "backslashreplace").strip()
    attempt |= {"http_status": reply.status_code, "bytes": len(body), "first_bytes": first}
    if reply.status_code in BLOCK_STATUSES or "cf-mitigated" in reply.headers or CHALLENGE.search(body[:4096]):
        attempt["state"] = "blocked"
    elif reply.status_code != 200:
        return attempt, body, requests.HTTPError(f"HTTP {reply.status_code}")
    else:
        attempt["state"] = "fetched" if body.startswith(b"%PDF") else "not_pdf"
    return attempt, body, None


def store_pdf(directory: Path, report: dict, attempt: dict, body: bytes) -> None:
    """Keep the PDF in the cache and its text in the store, and complete the attempt."""
    records = page_records(report, body)
    if not records:
        attempt["state"] = "not_pdf"
        return
    empty = sum(record["state"] == "no_text" for record in records)
    attempt |= {"pdf_sha256": records[0]["pdf_sha256"], "pages_total": len(records), "pages_without_text": empty}
    if empty == len(records):
        attempt["state"] = "no_text"
    cache = Path(os.environ.get("TRUSTEE_CACHE") or ROOT / ".cache" / "trustee")
    cache.mkdir(parents=True, exist_ok=True)
    (cache / f"{key(report)}.pdf").write_bytes(body)
    pages = directory / "pages" / f"{key(report)}.jsonl"
    pages.parent.mkdir(parents=True, exist_ok=True)
    lines = [json.dumps(record, ensure_ascii=False) + "\n" for record in records]
    pages.write_text("".join(lines), encoding="utf-8", newline="\n")


def add_attempt(directory: Path, attempt: dict) -> None:
    path = directory / ATTEMPTS_NAME
    new = not path.exists()
    with open(path, "a", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, ATTEMPT_FIELDS, lineterminator="\n")
        if new:
            writer.writeheader()
        writer.writerow(attempt)


def run(directory: Path, wait: float, limit: int | None) -> int:
    """Ask for the reports of the queue. Return 0 at its end, 2 at a block or in the pause after one."""
    register, attempts = read_csv(directory / REGISTER_NAME), read_attempts(directory)
    blocks = [datetime.fromisoformat(row["time"]) for row in attempts if row["state"] == "blocked"]
    if blocks and now() < max(blocks) + PAUSE:
        print(f"the server blocked at {max(blocks).isoformat()}: no request before {(max(blocks) + PAUSE).isoformat()}")
        return 2
    last = datetime.fromisoformat(attempts[-1]["time"]) if attempts else None
    for report in queue(register, attempts)[:limit]:
        if last:
            time.sleep(max(0.0, wait - (now() - last).total_seconds()))
        attempt, body, error = ask(report)
        if attempt["state"] == "fetched":
            store_pdf(directory, report, attempt, body)
        add_attempt(directory, attempt)
        last = now()
        shown = [attempt[field] for field in ("time", "state", "http_status", "bytes")]
        print(key(report), *shown, flush=True)
        if error:
            raise data_fetch_error(MODULE, error) from error
        if attempt["state"] == "blocked":
            print("blocked: the run stops")
            return 2
    states = list(report_states(register, read_attempts(directory)).values())
    print("ok: " + ", ".join(f"{states.count(state)} {state}" for state in sorted(set(states))))
    return 0


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fetch the trustee annual reports, slowly.")
    parser.add_argument("directory", type=Path)
    parser.add_argument("--wait", type=float, default=60, help="seconds between 2 requests")
    parser.add_argument("--limit", type=int, help="the largest number of requests of this run")
    options = parser.parse_args(arguments)
    return run(options.directory, options.wait, options.limit)


if __name__ == "__main__":
    sys.exit(main())
