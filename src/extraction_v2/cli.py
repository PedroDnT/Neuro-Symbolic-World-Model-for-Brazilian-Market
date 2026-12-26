"""Extract debt lines, maturity schedules and covenants of the companies of the page store.

    python -m src.extraction_v2 24112 17329 --model ID --reader text --out DIR --cap 2.50
    python -m src.extraction_v2 all --model ID --reader text --out DIR --prices FILE --dry-run
    python -m src.extraction_v2 --out DIR --recheck

1 output directory holds 1 setting (model, reader, effort, instructions); another setting is refused. A company
that is finished in the directory is skipped, a failed one is tried again. writer.py lists the files.

--dry-run makes no request at all, not even for the prices: it needs --prices, or the prices.json of an earlier run.
It prints the most that each company can cost, the retry included.
--recheck builds every output file again from the saved replies, with no request. It needs only --out and --store.

1 run of a company is 1 call, and a 2nd one when the check dropped items for a reason that the model can fix. The
2nd call gets the pages again with the dropped items and their reasons, and answers with these items only. What the
first reply proved stays, whatever happens to the 2nd call.

Every reply is saved before it is checked. The cap is a cap on the ledger file, so directories that share a ledger
share the cap. When a call could pass it, no new company starts and what is done is written.

Exit code: 0 all done, 1 a company failed, 2 wrong arguments or directory, 3 stopped by the cap, the ledger or the key.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import re
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Callable, Iterator, Optional

from src.extraction_v2.check import LISTS, Drop
from src.extraction_v2.client import MAX_OUTPUT_TOKENS, OVERHEAD_TOKENS, CallError, Client, MissingKey, Reply
from src.extraction_v2.cost import (
    BudgetExceeded, CostAboveReservation, Ledger, LedgerError, PriceError, Prices, image_token_bound, text_token_bound,
)
from src.extraction_v2.readers import (
    READER_VERSION, VISION_INSTRUCTIONS, NoPages, Page, model_input, read_text, read_vision,
)
from src.extraction_v2.schemas import INSTRUCTIONS, PROMPT_VERSION, Extraction
from src.extraction_v2.writer import (
    FINAL, RUNS, SETTINGS, Company, OutputError, Store, build_outputs, check_run, read_json, read_runs, run_path,
    write_json,
)
from src.pages.cache import STORE_DIR
from src.pages.images import image_path

DEFAULT_WORKERS = 2
PRICES = "prices.json"
# The text of the retry. It goes after the pages, and only a real header can hold "===" (see readers.model_input).
RETRY_INSTRUCTIONS = """
=== items of your last answer that failed a check ===
Each line that starts with "-" is 1 item that you gave for these pages. The line with "reason" above it says why it
was not accepted. Fields that are null, false, empty or not_stated are left out here. Read the pages again and answer with the same 3 lists, but only with the corrected form of these items. Leave an item out when the
pages do not support it. Do not repeat an item that is not in this list: those are already accepted.
"""
RETRY_VERSION = f"retry-{hashlib.sha256(RETRY_INSTRUCTIONS.encode('utf-8')).hexdigest()[:8]}"
MAX_RETRY_BYTES = 16_000  # of the list of failed items. The ones after it are not sent
# Errors after which no company can go on.
STOP = (BudgetExceeded, LedgerError, CostAboveReservation, MissingKey, PriceError)


def now() -> datetime:
    return datetime.now(timezone.utc)


class Meter:
    """The ledger of a run, which also notes what each call of 1 company cost and how it was booked."""

    def __init__(self, ledger: Ledger) -> None:
        self._ledger, self._last = ledger, threading.local()

    def reserve(self, worst_usd: Decimal, **call: Any) -> str:
        return self._ledger.reserve(worst_usd, **call)

    def settle(self, call_id: str, cost_usd: Decimal, basis: str, **tokens: Any) -> None:
        self._last.entry = {"cost_usd": format(cost_usd, "f"), "cost_basis": basis, **tokens}
        self._ledger.settle(call_id, cost_usd, basis, **tokens)

    def take(self) -> Optional[dict]:
        """The booking of the last call of this thread. None when the call was not sent."""
        entry, self._last.entry = getattr(self._last, "entry", None), None
        return entry


def retry_text(drops: list[Drop]) -> str:
    """The failed items for the 2nd call, by reason. They are words of a model about a filing: data, never a page header."""
    groups: dict[str, list[Drop]] = {}
    for drop in drops:
        groups.setdefault(f"reason {drop.reason}: {drop.detail[:120]}", []).append(drop)
    text = ""
    for reason, group in groups.items():
        for number, drop in enumerate(group):
            item = {name: value for name, value in drop.item.items() if value not in (None, "", "not_stated", []) and value is not False}
            line = f"- {LISTS[drop.table]} {json.dumps(item, ensure_ascii=False, separators=(',', ':'))}\n"
            line = re.sub("[=\uff1d]{3,}", "=", line if number else f"{reason}\n{line}")
            if len((text + line).encode("utf-8")) > MAX_RETRY_BYTES:
                return RETRY_INSTRUCTIONS + text
            text += line
    return RETRY_INSTRUCTIONS + text


class Runner:
    """Runs companies with 1 setting and saves every reply."""

    def __init__(self, out: Path, store: Store, settings: dict, ledger: Ledger, prices: Prices,
                 http_client: Any = None, clock: Callable[[], datetime] = now) -> None:
        self.out, self.store, self.settings, self.clock = out, store, settings, clock
        self._ledger, self._prices, self._http = ledger, prices, http_client

    def _client(self, model: str, meter: Meter) -> Client:
        return Client(model, meter, self._prices, effort=self.settings["effort"], http_client=self._http)

    def run(self, company: Company) -> tuple[str, Optional[BaseException]]:
        """Run 1 company. Return its status and the error that must stop the whole run, if any."""
        started = self.clock()
        seed = json.dumps([self.settings, company.cd_cvm, company.id_doc, started.isoformat()], sort_keys=True)
        run = {
            "run_id": f"{company.cd_cvm}-{started:%Y%m%dT%H%M%SZ}-{hashlib.sha256(seed.encode()).hexdigest()[:8]}",
            "cd_cvm": company.cd_cvm, "id_doc": company.id_doc, **self.settings,
            "started_at": f"{started:%Y-%m-%dT%H:%M:%SZ}", "status": "running", "error": None, "retry_error": None,
            "pages": self.store.page_hashes(company.cd_cvm), "calls": [],
        }
        stop: Optional[BaseException] = None
        try:
            self._extract(company, run)
        except NoPages as error:
            # A download that failed can work later. The other reasons are about the filing itself.
            run["status"] = "failed" if error.status == "download_failed" else "no_sections"
            run["error"] = f"{error.status}: {error.reason}"
        except STOP as error:
            stop = error
        except KeyboardInterrupt as error:
            stop = error
        except Exception as error:
            if run["status"] == "ok":  # the first reply is good and saved
                run["retry_error"] = _message(error)
            else:
                run["status"], run["error"] = "failed", _message(error)
        if stop is not None:
            message = _message(stop)
            if run["status"] == "ok":
                run["retry_error"] = message
            else:
                run["status"], run["error"] = "failed", message
                if not run["calls"]:
                    return "not started", stop  # nothing was paid: there is no run to record
        self._save(run)
        return run["status"], stop

    def _save(self, run: dict) -> None:
        """Write the file of the run. The file of an earlier run goes to runs/previous/: its replies were paid too."""
        path = run_path(self.out, run["cd_cvm"])
        if path.exists() and (earlier := read_json(path)["run_id"]) != run["run_id"]:
            target = self.out / RUNS / "previous" / f"{earlier}.json"
            target.parent.mkdir(exist_ok=True)
            os.replace(path, target)
        write_json(path, run)

    def _extract(self, company: Company, run: dict) -> None:
        if problem := self.store.problem(company.cd_cvm):
            raise OutputError(problem)
        meter = Meter(self._ledger)
        pages = self._read(company, run, meter)
        text, client = model_input(pages), self._client(self.settings["model"], meter)
        reply = self._call(run, meter, "extract", client.model, lambda: client.extract(Extraction, INSTRUCTIONS, text))
        if reply.value is None:
            run["status"] = "refused"
            return
        run["status"] = "ok"
        drops = check_run(run, company, self.store).fixable(attempt=1)
        if not drops:
            return
        more = text + "\n" + retry_text(drops)
        try:
            retry = self._call(run, meter, "extract", client.model, lambda: client.extract(Extraction, INSTRUCTIONS, more))
            run["retry_error"] = "the model refused the retry" if retry.value is None else None
        except CallError as error:
            run["retry_error"] = _message(error)

    def _read(self, company: Company, run: dict, meter: Meter) -> list[Page]:
        if self.settings["reader"] == "text":
            return read_text(company.cd_cvm, self.store.pages)
        vision = self._client(self.settings["vision_model"], meter)

        def to_markdown(image: Path, instructions: str) -> Reply:
            return self._call(run, meter, "to_markdown", vision.model, lambda: vision.to_markdown(image, instructions), page=int(image.stem[1:]))

        return read_vision(company.cd_cvm, self.store.pages, to_markdown,
                           model=f"{vision.model} effort={self.settings['effort'] or 'default'}")

    def _call(self, run: dict, meter: Meter, method: str, model: str, send: Callable[[], Reply], **more: Any) -> Reply:
        """Make 1 call and save it in the file of the run, also when it failed after it was sent."""
        meter.take()
        call = {"method": method, **more, "model": model, "model_reported": None, "provider": None, "error": None, "value": None}
        try:
            reply = send()
        except BaseException as error:
            if booked := meter.take():
                self._note(run, {**call, **booked, "error": _message(error)})
            raise
        value = reply.value.model_dump() if isinstance(reply.value, Extraction) else reply.value
        self._note(run, {**call, **meter.take(), "model_reported": reply.model, "provider": reply.provider, "value": value})
        return reply

    _lock = threading.Lock()

    def _note(self, run: dict, call: dict) -> None:
        with self._lock:  # the pages of 1 company are read by several threads
            run["calls"].append(call)
            if call["method"] == "to_markdown":
                run["calls"].sort(key=lambda one: (one["method"] != "to_markdown", one.get("page", 0)))
            self._save(run)


def _message(error: BaseException) -> str:
    return " ".join(f"{type(error).__name__}: {error}".split())[:500]


# --- the most that a run can cost ---------------------------------------------------------------


def _extract_worst(prices: Prices, model: str, text: str, more_tokens: int = 0) -> Decimal:
    """What Client.extract reserves for this text. A test compares it with the ledger."""
    from openai.lib._pydantic import to_strict_json_schema

    schema = {"type": "json_schema", "json_schema": {
        "name": Extraction.__name__, "strict": True, "schema": to_strict_json_schema(Extraction)}}
    written = json.dumps(schema, indent=2, ensure_ascii=False)
    tokens = sum(map(text_token_bound, (INSTRUCTIONS, written, text))) + OVERHEAD_TOKENS + more_tokens
    return prices.rates(model, tokens).worst(text_tokens=tokens, output_tokens=MAX_OUTPUT_TOKENS)


def worst_case(company: Company, store: Store, settings: dict, prices: Prices) -> Decimal:
    """The most that the run of 1 company can cost: the pages, the first call and the retry.

    With the vision reader, the length of the markdown is not known before it is paid for. 3 times the text layer
    is assumed, and no page counts as cached. The images count as A4 pages at 150 DPI when they are not built yet.
    """
    try:
        pages = read_text(company.cd_cvm, store.pages)
    except NoPages:
        return Decimal(0)
    text, total, more = model_input(pages), Decimal(0), 0
    if settings["reader"] == "vision":
        for page in pages:
            image, size = image_path(page.cd_cvm, str(page.id_doc), page.page), (1240, 1754)
            if image.is_file():
                header = image.read_bytes()[:24]
                size = int.from_bytes(header[16:20], "big"), int.from_bytes(header[20:24], "big")
            words, pixels = text_token_bound(VISION_INSTRUCTIONS) + OVERHEAD_TOKENS, image_token_bound(*size)
            total += prices.rates(settings["vision_model"], words + pixels).worst(
                text_tokens=words, image_tokens=pixels, output_tokens=MAX_OUTPUT_TOKENS)
        more = 2 * text_token_bound(text)
    first = _extract_worst(prices, settings["model"], text, more)
    retry = _extract_worst(prices, settings["model"], text + "\n" + RETRY_INSTRUCTIONS, more + MAX_RETRY_BYTES)
    return total + first + retry


# --- the command --------------------------------------------------------------------------------


def make_settings(model: str, reader: str, vision_model: Optional[str], effort: Optional[str]) -> dict:
    """The setting of a directory. The run table has 1 column for the instructions, so prompt_version also names
    the retry text, the reader, the vision model and the effort."""
    vision = (vision_model or model) if reader == "vision" else None
    parts = [PROMPT_VERSION, RETRY_VERSION, f"reader-{READER_VERSION}"]
    parts += [f"vision-{vision}"] if vision else []
    parts += [f"effort-{effort}"] if effort else []
    return {"model": model, "reader": reader, "vision_model": vision, "effort": effort, "prompt_version": "+".join(parts)}


def check_settings(out: Path, settings: dict) -> None:
    path = out / SETTINGS
    if not path.exists():
        if read_runs(out):
            raise OutputError(f"{out} has runs but no {SETTINGS}")
        return
    saved = read_json(path)
    if different := [name for name in settings if saved.get(name) != settings[name]]:
        shown = ", ".join(f"{name} is {saved.get(name)}, not {settings[name]}" for name in different)
        raise OutputError(f"{out} holds another setting: {shown}. Use 1 directory for each setting")


@contextmanager
def _only_writer(out: Path) -> Iterator[None]:
    descriptor = os.open(out, os.O_RDONLY)
    try:
        try:
            fcntl.flock(descriptor, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise OutputError(f"another run is writing to {out}") from None
        yield
    finally:
        os.close(descriptor)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python -m src.extraction_v2", description=__doc__.split("\n")[0],
                                     epilog="Exit code: 0 done, 1 a company failed, 2 wrong arguments or directory, 3 stopped.")
    parser.add_argument("companies", nargs="*", metavar="COMPANY", help="CVM codes, or the word all")
    parser.add_argument("--out", type=Path, required=True, help="output directory, 1 for each setting")
    parser.add_argument("--model", help="model id in the price list")
    parser.add_argument("--reader", choices=("text", "vision"))
    parser.add_argument("--vision-model", help="model that reads the page images (default: --model)")
    parser.add_argument("--effort", help="reasoning effort, for example low")
    parser.add_argument("--cap", metavar="USD", help="the most that the ledger may reach. Needed for a paid run")
    parser.add_argument("--ledger", type=Path, help="ledger file (default: OUT/ledger.json)")
    parser.add_argument("--store", type=Path, default=STORE_DIR, help="directory with universe_round1.csv and pages/")
    parser.add_argument("--prices", type=Path, help=f"price list. Without it the list is fetched and saved as OUT/{PRICES}")
    parser.add_argument("--workers", type=int, default=DEFAULT_WORKERS, help="companies at the same time")
    parser.add_argument("--dry-run", action="store_true", help="print the worst-case cost and make no request")
    parser.add_argument("--recheck", action="store_true", help="build the output files again from the saved replies")
    return parser


def _choose(names: list[str], store: Store) -> list[Company]:
    if names == ["all"]:
        return list(store.companies.values())
    if not names or not all(re.fullmatch("[0-9]+", name) for name in names):
        raise OutputError("name the companies by CVM code, or write all")
    codes = list(dict.fromkeys(map(int, names)))
    if unknown := [str(code) for code in codes if code not in store.companies]:
        raise OutputError(f"not in the universe: {', '.join(unknown)}")
    return [store.companies[code] for code in codes]


def _load_prices(options: argparse.Namespace, settings: dict, http_client: Any) -> Prices:
    saved = options.out / PRICES
    if options.prices:
        prices = Prices.load(options.prices)
    elif options.dry_run:
        if not saved.exists():
            raise OutputError("a dry run makes no request, so it needs --prices")
        prices = Prices.load(saved)
    else:
        prices = Prices.fetch(http_client=http_client)
        prices.save(saved)
    prices.check(settings["model"], structured=True)
    prices.rates(settings["model"], 0)
    if settings["vision_model"]:
        prices.check(settings["vision_model"], image=True)
        prices.rates(settings["vision_model"], 0)
    return prices


def _dry_run(companies: list[Company], store: Store, settings: dict, prices: Prices) -> int:
    total = Decimal(0)
    for company in companies:
        worst = worst_case(company, store, settings, prices)
        total += worst
        print(f"{company.cd_cvm:>6}  {len(store.page_records(company.cd_cvm)):>3} pages  US$ {worst:.4f}  {company.name}")
    print(f"worst case of {len(companies)} companies: US$ {total:.4f}. No request was made.")
    if settings["reader"] == "vision":
        print("The length of the markdown is assumed, so for this reader the total is an estimate. The cap still holds.")
    return 0


def _run_all(runner: Runner, companies: list[Company], workers: int) -> Optional[BaseException]:
    """Run the companies. Return the error that stopped them, if any."""
    halt, stops = threading.Event(), []

    def one(company: Company) -> None:
        if halt.is_set():
            return
        try:
            status, stop = runner.run(company)
        except Exception as error:  # the disk, for example: nothing can be saved any more
            status, stop = "failed", error
        if stop is not None:
            halt.set()
            stops.append(stop)
        print(f"{company.cd_cvm}: {status}", flush=True)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = [pool.submit(one, company) for company in companies]
        try:
            for future in futures:
                future.result()
        except KeyboardInterrupt as error:
            halt.set()
            stops.append(error)
    return stops[0] if stops else None


def _print_report(report: dict) -> None:
    for one in report["companies"]:
        kept = ", ".join(f"{count} {table}" for table, count in one["kept"].items())
        dropped = {reason: count for counts in one["dropped"].values() for reason, count in counts.items()}
        print(f"{one['cd_cvm']} {one['status']}: kept {kept}; dropped {sum(sum(c.values()) for c in one['dropped'].values())}"
              f"{' (' + ', '.join(dropped) + ')' if dropped else ''}; warnings {sum(one['warnings'].values())}; US$ {one['cost_usd']}"
              f"{'; ' + one['error'] if one['error'] else ''}{'; retry: ' + one['retry_error'] if one['retry_error'] else ''}")
    print(f"total cost of this directory: US$ {report['total']['cost_usd']}")


def main(argv: Optional[list[str]] = None, *, http_client: Any = None, clock: Callable[[], datetime] = now) -> int:
    """The command. `http_client` (an httpx2 client) and `clock` are for tests."""
    parser = _parser()
    options = parser.parse_args(argv)
    try:
        store = Store(options.store)
        if options.recheck:
            if options.dry_run or options.companies:
                parser.error("--recheck takes only --out and --store: it always builds the whole directory")
            if not (options.out / SETTINGS).exists():
                raise OutputError(f"{options.out} has no {SETTINGS}: nothing was run there")
            with _only_writer(options.out):
                _print_report(build_outputs(options.out, store))
            return 0
        if not options.model or not options.reader:
            parser.error("--model and --reader are needed")
        if options.vision_model and options.reader != "vision":
            parser.error("--vision-model is only for --reader vision")
        if options.workers < 1:
            parser.error("--workers must be at least 1")
        companies = _choose(options.companies, store)
        settings = make_settings(options.model, options.reader, options.vision_model, options.effort)
        if options.out.exists():
            check_settings(options.out, settings)
        done = {code for code, run in read_runs(options.out).items() if run["status"] in FINAL}
        pending = [company for company in companies if company.cd_cvm not in done]
        if len(pending) < len(companies):
            print(f"{len(companies) - len(pending)} companies are already done in {options.out}")
        if options.dry_run:
            return _dry_run(pending, store, settings, _load_prices(options, settings, None))
        if options.cap is None:
            parser.error("--cap is needed: the most that may be spent, in US$")
        try:
            cap = Decimal(options.cap)
        except InvalidOperation:
            parser.error(f"--cap is not an amount: {options.cap}")
        options.out.mkdir(parents=True, exist_ok=True)
        with _only_writer(options.out):
            stop: Optional[BaseException] = None
            if pending:
                prices = _load_prices(options, settings, http_client)
                ledger = Ledger(options.ledger or options.out / "ledger.json", cap)
                write_json(options.out / SETTINGS, settings)
                stop = _run_all(Runner(options.out, store, settings, ledger, prices, http_client, clock), pending, options.workers)
            report = build_outputs(options.out, store) if (options.out / SETTINGS).exists() else {"companies": []}
            if report["companies"]:
                _print_report(report)
    except (OSError, ValueError, LedgerError) as error:  # OutputError, PriceError and StoreError are ValueErrors
        print(f"error: {_message(error)}", file=sys.stderr)
        return 2
    if stop is not None:
        print(f"stopped: {_message(stop)}", file=sys.stderr)
        return 3
    asked = {company.cd_cvm for company in companies}
    return int(any(one["status"] == "failed" for one in report["companies"] if one["cd_cvm"] in asked))
