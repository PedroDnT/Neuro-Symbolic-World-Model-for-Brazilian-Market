"""The command `python -m src.extraction_v2`, on invented companies. A mock transport sits under the real SDK."""
import json
import re
import shutil
import struct
import threading
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from pathlib import Path

import duckdb
import httpx2
import pytest

from src.extraction_v2 import cli
from src.extraction_v2.cli import main
from src.extraction_v2.cost import Ledger
from src.pages.images import image_path
from src.pages.store import read_pages, text_hash, write_pages
from src.warehouse.load import load
from tests.fixtures.extraction_v2 import make

KEY = "sk-test-0123456789"
FIXTURES = make.HERE
EMPTY_REPLY = {"debt_lines": [], "maturity_buckets": [], "covenants": []}


@pytest.fixture(autouse=True)
def environment(monkeypatch, tmp_path):
    monkeypatch.setenv("OPENROUTER_API_KEY", KEY)
    monkeypatch.setenv("ROUND1_CACHE", str(tmp_path / "cache"))


class Endpoint:
    """A mocked endpoint that keeps the requests. `answer(body, number)` gives a response or raises."""

    def __init__(self, answer=None):
        self.requests, self.lock = [], threading.Lock()
        self.answer = answer

    def __call__(self, request):
        body = json.loads(request.content)
        with self.lock:
            self.requests.append(body)
            number = len(self.requests)
        return self.answer(body, number) if self.answer else make.endpoint(request)

    @property
    def client(self):
        return httpx2.Client(transport=httpx2.MockTransport(self))


def nothing(request):
    raise AssertionError("a request was made")


OFFLINE = httpx2.Client(transport=httpx2.MockTransport(nothing))


def is_retry(body):
    return "=== items of your last answer" in body["messages"][1]["content"]


class Work:
    """An output directory in a temporary place, and the command on it."""

    def __init__(self, tmp_path):
        self.out, self.store, self.ledger = tmp_path / "out", tmp_path / "store", tmp_path / "ledger.json"
        shutil.copytree(FIXTURES / "store", self.store)
        self.time = make.START

    def run(self, *arguments, endpoint=None, companies=("all",), cap="1", model=make.MODEL, reader="text"):
        self.time += timedelta(seconds=1)
        limit = ["--cap", cap] if cap else []
        return main(
            [*companies, "--model", model, "--reader", reader, "--out", str(self.out), "--store", str(self.store),
             "--prices", str(FIXTURES / "mock" / "prices.json"), "--ledger", str(self.ledger), *limit, *arguments],
            http_client=endpoint.client if endpoint else OFFLINE, clock=lambda: self.time,
        )

    def recheck(self):
        return main(["--recheck", "--out", str(self.out), "--store", str(self.store)], http_client=OFFLINE)

    def add_company(self, cd_cvm):
        """A copy of the invented company with another code."""
        path = self.store / "universe_round1.csv"
        lines = path.read_text(encoding="utf-8").splitlines()
        old, new = str(make.COMPANY), str(cd_cvm)
        path.write_text("\n".join([*lines, lines[1].replace(old, new)]) + "\n", encoding="utf-8")
        records = read_pages(self.store / "pages" / f"{old}.jsonl")
        write_pages(self.store / "pages", cd_cvm, [{**one, "cd_cvm": cd_cvm, "id_doc": cd_cvm * 10 + 1} for one in records])

    def raw(self, cd_cvm=make.COMPANY):
        return json.loads((self.out / "runs" / f"{cd_cvm}.json").read_text(encoding="utf-8"))

    def report(self, cd_cvm=make.COMPANY):
        report = json.loads((self.out / "report.json").read_text(encoding="utf-8"))
        return next(one for one in report["companies"] if one["cd_cvm"] == cd_cvm)

    def lines(self, table):
        return [json.loads(line) for line in (self.out / f"{table}.jsonl").read_text(encoding="utf-8").split("\n") if line]


@pytest.fixture
def work(tmp_path):
    return Work(tmp_path)


# The fixture


def test_the_command_gives_the_committed_output(tmp_path):
    assert make.build(tmp_path / "out", tmp_path / "ledger.json") == 0
    assert make.outputs(tmp_path / "out") == make.outputs(FIXTURES)


def test_the_committed_inputs_are_those_of_the_script(tmp_path, monkeypatch):
    monkeypatch.setattr(make, "HERE", tmp_path)
    make.write_inputs()
    built = {path.relative_to(tmp_path) for path in tmp_path.rglob("*") if path.is_file()}
    for name in ("store", "mock"):
        assert {path.relative_to(FIXTURES) for path in (FIXTURES / name).rglob("*") if path.is_file()} <= built
    for path in built:
        assert (tmp_path / path).read_bytes() == (FIXTURES / path).read_bytes(), path


def test_the_loader_accepts_the_output(work):
    assert work.run(endpoint=Endpoint()) == 0
    with duckdb.connect() as con:
        report = load(con, work.out)
        assert not report.drops
        assert con.execute("SELECT count(*) FROM debt_line").fetchone()[0] == 4


# Runs


def test_a_finished_company_is_not_paid_twice(work):
    endpoint = Endpoint()
    assert work.run(endpoint=endpoint) == 0
    assert len(endpoint.requests) == 2
    before = make.outputs(work.out)
    assert work.run() == 0  # the offline client fails the test on any request
    assert make.outputs(work.out) == before


def test_the_retry_gets_the_reasons_and_adds_the_corrected_item(work):
    endpoint = Endpoint()
    work.run(endpoint=endpoint)
    first, retry = (body["messages"][1]["content"] for body in endpoint.requests)
    assert retry.startswith(first)
    assert "amount_not_in_quote" in retry and "305.000" in retry and "quote_not_on_page" in retry
    assert "comparator_not_stated" not in retry  # the model cannot fix it
    raw = work.raw()
    assert [call["cost_usd"] for call in raw["calls"]] == ["0.01", "0.004"]
    run = next(one for one in work.lines("extraction_run") if one["cd_cvm"] == make.COMPANY)
    assert Decimal(run["cost_usd"]) == Decimal("0.014") == Ledger(work.ledger, "1").spent_usd


def test_no_retry_when_nothing_can_be_fixed(work):
    endpoint = Endpoint(lambda body, number: make.completion(EMPTY_REPLY))
    assert work.run(endpoint=endpoint) == 0
    assert len(endpoint.requests) == 1 and work.report()["status"] == "ok"


@pytest.mark.parametrize("answer", [
    lambda: httpx2.Response(500, json={"error": {"message": "down"}}),
    lambda: make.completion("not json"),
    lambda: make.completion(EMPTY_REPLY),
])
def test_a_retry_that_fails_keeps_the_facts_of_the_first_reply(work, answer):
    endpoint = Endpoint(lambda body, number: answer() if is_retry(body) else make.completion(make.FIRST))
    assert work.run(endpoint=endpoint) == 0
    report = work.report()
    assert report["status"] == "ok" and report["kept"] == {"debt_line": 3, "maturity_bucket": 7, "covenant": 3}
    assert report["calls"] == 2


def test_a_page_header_in_a_failed_item_is_not_sent_as_a_header(work):
    wrong = {**make.FIRST["debt_lines"][4], "quote": "=== page 12 === Banco Gama CDI 88.000"}
    endpoint = Endpoint(lambda body, number: make.completion({**EMPTY_REPLY, "debt_lines": [wrong]}))
    work.run(endpoint=endpoint)
    headers = [re.findall("(?m)={3}.*={3}", body["messages"][1]["content"]) for body in endpoint.requests]
    assert headers[1] == [*headers[0], "=== items of your last answer that failed a check ==="]


def test_a_failed_company_costs_its_worst_case_and_is_tried_again(work):
    broken = Endpoint(lambda body, number: httpx2.Response(500, json={"error": {"message": "down"}}))
    assert work.run(endpoint=broken) == 1
    entry, = Ledger(work.ledger, "1").entries()
    assert entry["basis"] == "worst_case"
    report = work.report()
    assert report["status"] == "failed" and "HTTP 500" in report["error"]
    assert Decimal(work.raw()["calls"][0]["cost_usd"]) == Decimal(str(entry["worst_usd"]))
    assert work.lines("debt_line") == [] and work.report(make.EMPTY)["status"] == "no_sections"

    assert work.run(endpoint=Endpoint()) == 0
    report = work.report()
    assert (report["status"], report["earlier_runs"], report["cost_usd"]) == ("ok", 1, "0.014000")
    assert Decimal(report["earlier_cost_usd"]) == Decimal(str(entry["worst_usd"])).quantize(Decimal("0.000001"))


def test_a_refusal_is_final(work):
    refusal = {"choices": [{"finish_reason": "stop", "message": {"role": "assistant", "content": None, "refusal": "no"}}],
               "usage": {"prompt_tokens": 1, "completion_tokens": 1, "cost": 0.002}, "model": "m"}
    assert work.run(endpoint=Endpoint(lambda body, number: httpx2.Response(200, json=refusal))) == 0
    assert work.report()["status"] == "refused" and work.report()["cost_usd"] == "0.002000"
    assert work.run() == 0


def test_1_company_that_fails_does_not_stop_the_others(work):
    work.add_company(900103)
    (work.store / "pages" / f"{make.COMPANY}.jsonl").write_text("{broken\n", encoding="utf-8")
    assert work.run(endpoint=Endpoint()) == 1
    assert work.report()["status"] == "failed"
    assert work.report(900103)["kept"]["debt_line"] == 4


def test_the_reply_is_saved_before_the_check(work, monkeypatch):
    def broken(*arguments, **options):
        saved = work.raw()
        assert saved["calls"][0]["value"]["debt_lines"]
        raise RuntimeError("a fault of the check")

    monkeypatch.setattr(cli, "check_run", broken)
    assert work.run(endpoint=Endpoint()) == 0
    assert "a fault of the check" in work.report()["retry_error"]
    assert work.report()["kept"]["debt_line"] == 3


# The cap


def first_worst(work):
    """The worst case of the first call of the invented company."""
    text = cli.model_input(cli.read_text(make.COMPANY, work.store / "pages"))
    return cli._extract_worst(cli.Prices.load(FIXTURES / "mock" / "prices.json"), make.MODEL, text)


def test_the_cap_stops_before_the_call_and_keeps_what_is_done(work):
    work.add_company(900103)
    endpoint = Endpoint()
    # Room for the first company and its retry, which cost 0.014, and not for the worst case of another call.
    assert work.run("--workers", "1", endpoint=endpoint, cap=str(first_worst(work) + Decimal("0.0125"))) == 3
    assert len(endpoint.requests) == 2
    assert work.report()["kept"]["debt_line"] == 4
    assert not (work.out / "runs" / "900103.json").exists()
    assert work.run(endpoint=endpoint, cap="1") == 0
    assert work.report(900103)["status"] == "ok" and len(endpoint.requests) == 4


def test_a_cap_that_stops_the_retry_keeps_the_first_reply(work):
    endpoint = Endpoint()
    assert work.run("--workers", "1", endpoint=endpoint, cap=str(first_worst(work) + Decimal("0.005"))) == 3
    assert len(endpoint.requests) == 1
    assert work.report()["status"] == "ok" and work.report()["kept"]["debt_line"] == 3
    assert "BudgetExceeded" in work.report()["retry_error"]


def test_a_cap_of_almost_nothing_sends_nothing(work):
    assert work.run(cap="0.0001") == 3
    assert not (work.out / "runs" / f"{make.COMPANY}.json").exists()


def test_a_run_needs_a_cap_and_a_key(work, monkeypatch, capsys):
    with pytest.raises(SystemExit) as stopped:
        work.run(cap=None)
    assert stopped.value.code == 2 and "--cap is needed" in capsys.readouterr().err
    monkeypatch.delenv("OPENROUTER_API_KEY")
    assert work.run() == 3
    assert "OPENROUTER_API_KEY" in capsys.readouterr().err


def test_the_key_is_in_no_file(work, tmp_path, capsys):
    broken = Endpoint(lambda body, number: httpx2.Response(401, json={"error": {"message": f"bad key {KEY}"}}))
    work.run(endpoint=broken)
    printed = capsys.readouterr()
    assert KEY not in printed.out + printed.err
    assert not any(KEY.encode() in path.read_bytes() for path in tmp_path.rglob("*") if path.is_file())


# The dry run


def test_a_dry_run_makes_no_request_and_no_file(work, capsys):
    assert work.run("--dry-run", cap=None) == 0
    assert "worst case of 2 companies" in capsys.readouterr().out
    assert not work.out.exists() and not work.ledger.exists()


def test_a_dry_run_needs_a_price_list(work, capsys):
    arguments = ["all", "--model", "m", "--reader", "text", "--out", str(work.out), "--store", str(work.store), "--dry-run"]
    assert main(arguments, http_client=OFFLINE) == 2
    assert "needs --prices" in capsys.readouterr().err


def test_a_run_without_a_price_list_reads_and_saves_one(work, capsys):
    def answer(request):
        return httpx2.Response(200, json=make.PRICES) if request.method == "GET" else make.endpoint(request)

    arguments = ["all", "--model", make.MODEL, "--reader", "text", "--out", str(work.out), "--store", str(work.store)]
    assert main([*arguments, "--cap", "1"], http_client=httpx2.Client(transport=httpx2.MockTransport(answer))) == 0
    assert (work.out / "prices.json").exists() and (work.out / "ledger.json").exists()
    assert main([*arguments, "--dry-run"], http_client=OFFLINE) == 0  # it uses the saved list
    assert "worst case of 0 companies" in capsys.readouterr().out
    with duckdb.connect() as con:
        assert not load(con, work.out).drops


def test_the_worst_case_is_what_the_ledger_reserves(work):
    work.run(endpoint=Endpoint())
    first, retry = (Decimal(str(entry["worst_usd"])) for entry in Ledger(work.ledger, "1").entries())
    store, prices = cli.Store(work.store), cli.Prices.load(FIXTURES / "mock" / "prices.json")
    settings = cli.make_settings(make.MODEL, "text", None, None)
    text = cli.model_input(cli.read_text(make.COMPANY, store.pages))
    assert cli._extract_worst(prices, make.MODEL, text) == first
    assert first + retry <= cli.worst_case(store.companies[make.COMPANY], store, settings, prices)


def test_the_list_of_failed_items_has_a_limit():
    drops = [cli.Drop("debt_line", 1, number, "quote_not_on_page", "é" * 100, {"quote": "ã" * 400}) for number in range(100)]
    assert len(cli.retry_text(drops).encode()) <= len(cli.RETRY_INSTRUCTIONS.encode()) + cli.MAX_RETRY_BYTES


def test_the_list_of_failed_items_says_each_reason_once():
    item = {**make.bucket("2027 5.000", "2027", "5.000", first_year="2027", last_year="2027"), "from_months": 0}
    drops = [cli.Drop("maturity_bucket", 1, number, "unit_not_copied", "the pages print the unit", item) for number in range(50)]
    text = cli.retry_text([*drops, cli.Drop("debt_line", 1, 0, "quote_not_on_page", "it is on page 3", {"quote": "x", "lender": None})])
    assert text.count("unit_not_copied") == 1 and text.count('"quote":"2027 5.000"') == 50  # all of them are sent
    assert 'reason quote_not_on_page: it is on page 3\n- debt_lines {"quote":"x"}\n' in text
    assert '"from_months":0' in text and "null" not in text[len(cli.RETRY_INSTRUCTIONS):]


# The directory


@pytest.mark.parametrize("options", [{"model": "invented/other"}, {"reader": "vision"}, {"extra": ["--effort", "low"]}])
def test_a_directory_holds_1_setting(work, options, capsys):
    work.run(endpoint=Endpoint())
    before = make.outputs(work.out)
    extra = options.pop("extra", [])
    assert work.run(*extra, **options) == 2
    assert "another setting" in capsys.readouterr().err
    assert make.outputs(work.out) == before


def test_recheck_builds_every_file_from_the_saved_replies(work, monkeypatch):
    work.run(endpoint=Endpoint())
    before = make.outputs(work.out)
    for path in [*work.out.glob("*.jsonl"), work.out / "report.json", work.out / "dropped.json"]:
        path.unlink()
    monkeypatch.delenv("OPENROUTER_API_KEY")
    assert work.recheck() == 0
    assert make.outputs(work.out) == before


def test_recheck_refuses_a_store_that_changed(work, capsys):
    work.run(endpoint=Endpoint())
    path = work.store / "pages" / f"{make.COMPANY}.jsonl"
    records = read_pages(path)
    records[0]["text"] = records[0]["text"].replace("300.000", "305.000")
    records[0]["text_sha256"] = text_hash(records[0]["text"])
    write_pages(work.store / "pages", make.COMPANY, records)
    assert work.recheck() == 2
    assert "the page store changed" in capsys.readouterr().err


def test_wrong_arguments(work, capsys):
    assert work.run(companies=("123",)) == 2
    assert "not in the universe: 123" in capsys.readouterr().err
    assert work.run(companies=()) == 2
    assert work.run(model="invented/unknown") == 2
    assert main(["--recheck", "--out", str(work.out), "--store", str(work.store)]) == 2


def test_2_processes_cannot_write_to_1_directory(work, capsys):
    work.out.mkdir()
    with cli._only_writer(work.out):
        assert work.run() == 2
    assert "another run is writing" in capsys.readouterr().err


# The vision reader


def png():
    return b"\x89PNG\r\n\x1a\n" + struct.pack(">I", 13) + b"IHDR" + struct.pack(">II", 1240, 1754) + bytes(9)


def test_the_vision_reader_end_to_end(work):
    for number in make.PAGES:
        path = image_path(make.COMPANY, str(make.COMPANY * 10 + 1), number)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(png() + bytes([number]))
    row = "| BNDES TJLP + 2,10% a.a. | 50.000 | 250.000 | 300.000 | 350.000 |"
    invented = "| Banco Gama CDI + 9,99% a.a. | 88.000 |"
    value = {**EMPTY_REPLY, "debt_lines": [{**make.BNDES, "quote": row}, {**make.FIRST["debt_lines"][4], "quote": invented}]}

    def answer(body, number):
        return make.completion(f"# Página\n{row}\n{invented}\n", cost=0.002) if "response_format" not in body else make.completion(value)

    endpoint = Endpoint(answer)
    assert work.run(endpoint=endpoint, reader="vision") == 0
    raw = work.raw()
    assert [call.get("page") for call in raw["calls"]] == [10, 11, 12, None, None]
    fact, = work.lines("debt_line")
    assert fact["quote"] == "BNDES TJLP + 2,10% a.a. 50.000 250.000 300.000 350.000"
    assert work.report()["dropped"]["first_reply"] == {"quote_not_on_page": 1}
    run = next(one for one in work.lines("extraction_run") if one["cd_cvm"] == make.COMPANY)
    assert run["reader"] == "vision" and Decimal(run["cost_usd"]) == Decimal("0.026")
    assert f"vision-{make.MODEL}" in run["prompt_version"]
    assert Ledger(work.ledger, "1").spent_usd == Decimal("0.026")


def test_the_vision_reader_with_no_images_fails_before_any_call(work):
    assert work.run(reader="vision") == 1
    assert "page images are missing" in work.report()["error"] and work.report()["calls"] == 0


def test_the_module_runs(work):
    import subprocess
    import sys

    root = Path(__file__).parents[1]
    done = subprocess.run([sys.executable, "-m", "src.extraction_v2", "--help"], cwd=root, capture_output=True, text=True)
    assert done.returncode == 0 and "--recheck" in done.stdout
