"""The slow, polite download queue of the trustee annual reports, from 2 sources.

    cvm             the document server of CVM. 1 request at a time, --wait seconds apart. The run stops
                    at a block, and a new run may start only 30 minutes later.
    investor_pages  the addresses of investor_pages.csv, on the sites of the issuers. At least 10 seconds
                    between 2 requests to 1 host. A block stops that host for good; the others go on.
                    The text must fit the register row (register.misfits): issuer, issue and year.

The client name is honest and there is no way around a block. HTTP 401, 403, 429 or 503, a challenge
page, or a page with a captcha or a login is a block. attempts.csv keeps 1 row per request:

    fetched         a PDF with text; pages/<protocol>_<version>.jsonl holds the text of each page
    no_text         a PDF, but no page has a text layer; its pages are stored with that state
    not_pdf         the server sent something else (an HTML page, or a PDF that does not open)
    other_document  a PDF of an investor page that does not fit the register row; it is not stored
    blocked         the server refused; this is about the host, not about the report
    failed          no usable answer (connection error or another HTTP status); the command raises

A report with no row is not_tried. When both sources give a report, the pages are those of CVM.
The PDFs are in .cache/trustee/<source>/ (or in the directory TRUSTEE_CACHE) and are not committed.

Run: python -m src.trustee.fetch store/trustee [--source cvm|investor_pages] [--wait SECONDS] [--limit N]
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
from urllib.parse import urljoin, urlsplit

import requests

from src.data_ingestion.download import ROOT
from src.extraction.sources import _pdf_pages
from src.pages.store import text_hash
from src.protocol import data_fetch_error
from src.trustee.register import REGISTER_NAME, key, misfits, read_csv

MODULE = "src/trustee/fetch.py"
CVM, INVESTOR = "cvm", "investor_pages"
CVM_HOSTS = {"www.rad.cvm.gov.br"}
HEADERS = {"User-Agent": "research-client/1.0"}
WAIT = {CVM: 60, INVESTOR: 10}
TIMEOUT = 300
MAX_HOPS = 5
PAUSE = timedelta(minutes=30)
BLOCK_STATUSES = {401, 403, 429, 503}
# The normal pages of the CVM server also load a script of Cloudflare, so its name alone is not a block.
CHALLENGE = re.compile(
    rb"<title>\s*(Attention Required!|Just a moment|Access denied)|captcha|type=[\"']?password", re.I
)
ATTEMPTS_NAME, INVESTOR_NAME = "attempts.csv", "investor_pages.csv"
ATTEMPT_FIELDS = [
    "protocol", "version", "source", "url", "host", "time", "http_status", "bytes", "first_bytes", "state",
    "pdf_sha256", "text_sha256", "pages_total", "pages_without_text",
]
DONE = {"fetched", "no_text"}
STATES = DONE | {"not_pdf", "other_document", "blocked", "failed", "not_tried"}


def now() -> datetime:
    return datetime.now(timezone.utc).replace(microsecond=0)


def read_attempts(directory: Path) -> list[dict]:
    path = directory / ATTEMPTS_NAME
    return read_csv(path) if path.exists() else []


def deciding_attempts(attempts: list[dict]) -> dict[str, dict]:
    """The attempt that gives the state of each tried report: CVM's PDF, else the other PDF, else the last one."""
    def rank(row: dict) -> int:
        return (row["state"] in DONE) * (2 if row["source"] == CVM else 1)

    chosen: dict[str, dict] = {}
    for row in attempts:
        if key(row) not in chosen or rank(row) >= rank(chosen[key(row)]):
            chosen[key(row)] = row
    return chosen


def report_states(register: list[dict], attempts: list[dict]) -> dict[str, str]:
    """The 1 state of each report."""
    chosen = deciding_attempts(attempts)
    return {key(row): chosen[key(row)]["state"] if key(row) in chosen else "not_tried" for row in register}


def cvm_queue(register: list[dict], attempts: list[dict]) -> list[dict]:
    """The reports to ask CVM for: those with no PDF at all and the least tried first, then 1 of each company."""
    states = report_states(register, attempts)
    mine = [row for row in attempts if row["source"] == CVM]
    tried, done = [key(row) for row in mine], {key(row) for row in mine if row["state"] in DONE}
    seen: dict[str, int] = {}
    ordered = []
    for position, row in enumerate(register):
        turn = seen[row["cd_cvm"]] = seen.get(row["cd_cvm"], 0) + 1
        if key(row) not in done:
            order = (states[key(row)] in DONE, tried.count(key(row)), turn, position)
            ordered.append((order, row | {"url": row["link"]}))
    return [row for _, row in sorted(ordered, key=lambda item: item[0])]


def investor_queue(register: list[dict], attempts: list[dict], addresses: list[dict]) -> list[dict]:
    """The addresses to ask for. Only a failed address is asked for again."""
    reports = {key(row): row for row in register}
    mine = [row for row in attempts if row["source"] == INVESTOR]
    asked = {(key(row), row["url"]) for row in mine if row["state"] != "failed"}
    done = {key(row) for row in mine if row["state"] in DONE}
    return [
        reports[key(row)] | {"url": row["url"]}
        for row in addresses
        if row["url"] and key(row) not in done and (key(row), row["url"]) not in asked
    ]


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


def document_hash(records: list[dict]) -> str:
    """1 hash for the text of all pages, to compare the 2 sources."""
    return text_hash("\f".join(record["text"] for record in records))


def store_pdf(directory: Path, report: dict, attempt: dict, body: bytes, keep_pages: bool) -> None:
    """Keep the PDF in the cache and its text in the store, and complete the attempt."""
    records = page_records(report, body)
    if not records:
        attempt["state"] = "not_pdf"
        return
    empty = sum(record["state"] == "no_text" for record in records)
    attempt |= {
        "pdf_sha256": records[0]["pdf_sha256"], "text_sha256": document_hash(records), "pages_total": len(records),
        "pages_without_text": empty,
    }
    if empty == len(records):
        attempt["state"] = "no_text"
    if attempt["source"] == INVESTOR and misfits(report, [record["text"] for record in records]):
        attempt["state"] = "other_document"
    cache = Path(os.environ.get("TRUSTEE_CACHE") or ROOT / ".cache" / "trustee") / attempt["source"]
    cache.mkdir(parents=True, exist_ok=True)
    (cache / f"{key(report)}.pdf").write_bytes(body)
    if attempt["state"] in DONE and keep_pages:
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


class Client:
    """Sends 1 request at a time, with `wait` seconds between 2 requests to 1 host, and none to a blocked host."""

    def __init__(self, source: str, wait: float, attempts: list[dict]):
        self.source, self.wait = source, wait
        self.last = {row["host"]: datetime.fromisoformat(row["time"]) for row in attempts}
        self.blocked = {row["host"] for row in attempts if row["source"] == INVESTOR and row["state"] == "blocked"}

    def allowed(self, url: str) -> bool:
        """Only the server of CVM for 1 source, and never that server for the other."""
        parts = urlsplit(url)
        return parts.scheme in {"http", "https"} and (parts.hostname in CVM_HOSTS) == (self.source == CVM)

    def ask(self, report: dict) -> tuple[dict, bytes, Exception | None]:
        """Ask for 1 report. Return the attempt, the body, and the error when there is no usable answer."""
        url, start = report["url"], urlsplit(report["url"]).hostname
        attempt = dict.fromkeys(ATTEMPT_FIELDS, "") | {
            "protocol": report["protocol"], "version": report["version"], "source": self.source, "url": url,
            "state": "failed",
        }
        for _ in range(MAX_HOPS):
            host = urlsplit(url).hostname
            if not self.allowed(url):
                raise ValueError(f"not an address of the source {self.source}: {url}")
            if host in self.blocked:  # a redirect to a host that refused before: no request
                self.blocked.add(start)
                return attempt | {"host": host, "time": now().isoformat(), "state": "blocked"}, b"", None
            if host in self.last:
                time.sleep(max(0.0, self.wait - (now() - self.last[host]).total_seconds()))
            attempt |= {"host": host, "time": now().isoformat()}
            try:
                reply = requests.get(url, headers=HEADERS, timeout=TIMEOUT, allow_redirects=False)
                body = reply.content
            except requests.RequestException as exc:
                return attempt, b"", exc
            finally:
                self.last[host] = now()
            if not (self.source == INVESTOR and reply.is_redirect):
                break
            url = urljoin(url, reply.headers["Location"])
        first = (body.lstrip()[:16].splitlines() or [b""])[0].decode("ascii", "backslashreplace").strip()
        attempt |= {"http_status": reply.status_code, "bytes": len(body), "first_bytes": first}
        is_pdf = body.startswith(b"%PDF")
        challenge = "cf-mitigated" in reply.headers or (not is_pdf and CHALLENGE.search(body))
        if reply.status_code in BLOCK_STATUSES or challenge:
            attempt["state"] = "blocked"
            self.blocked |= {host, start}
        elif reply.status_code != 200:
            return attempt, body, requests.HTTPError(f"HTTP {reply.status_code}")
        else:
            attempt["state"] = "fetched" if is_pdf else "not_pdf"
        return attempt, body, None


def run(directory: Path, source: str, wait: float, limit: int | None) -> int:
    """Ask for the reports of the queue. Return 0 at its end, 2 when CVM blocks or blocked less than 30 minutes ago."""
    register, attempts = read_csv(directory / REGISTER_NAME), read_attempts(directory)
    mine = [row for row in attempts if row["source"] == source]
    if source == CVM:
        blocks = [datetime.fromisoformat(row["time"]) for row in mine if row["state"] == "blocked"]
        if blocks and now() < max(blocks) + PAUSE:
            print(f"CVM blocked at {max(blocks).isoformat()}: no request before {(max(blocks) + PAUSE).isoformat()}")
            return 2
        waiting = cvm_queue(register, attempts)
    else:
        waiting = investor_queue(register, attempts, read_csv(directory / INVESTOR_NAME))
    client, errors = Client(source, wait, mine), []
    for report in waiting[:limit]:
        if urlsplit(report["url"]).hostname in client.blocked:
            continue
        attempt, body, error = client.ask(report)
        if attempt["state"] == "fetched":
            chosen = deciding_attempts(read_attempts(directory)).get(key(report))
            from_cvm = chosen is not None and chosen["state"] in DONE and chosen["source"] == CVM
            store_pdf(directory, report, attempt, body, keep_pages=source == CVM or not from_cvm)
        add_attempt(directory, attempt)
        print(key(report), *(attempt[field] for field in ("time", "host", "state", "http_status", "bytes")), flush=True)
        if error:
            errors.append(error)
        if source == CVM and errors:
            break
        if source == CVM and attempt["state"] == "blocked":
            print("blocked: the run stops")
            return 2
    if errors:
        print(f"{len(errors)} failed requests", file=sys.stderr)
        raise data_fetch_error(MODULE, errors[0]) from errors[0]
    states = list(report_states(register, read_attempts(directory)).values())
    print("ok: " + ", ".join(f"{states.count(state)} {state}" for state in sorted(set(states))))
    return 0


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fetch the trustee annual reports, slowly.")
    parser.add_argument("directory", type=Path)
    parser.add_argument("--source", choices=sorted(WAIT), default=CVM)
    parser.add_argument("--wait", type=float, help="seconds between 2 requests to 1 host (60 for cvm, else 10)")
    parser.add_argument("--limit", type=int, help="the largest number of reports of this run")
    options = parser.parse_args(arguments)
    wait = WAIT[options.source] if options.wait is None else options.wait
    return run(options.directory, options.source, wait, options.limit)


if __name__ == "__main__":
    sys.exit(main())
