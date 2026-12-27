"""The register, the download queue, the split and the check of the trustee reports. Invented data, a local server."""
import csv
import json
import threading
import zipfile
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from src.trustee import check_fetch, fetch, register
from tests.fixtures.pages.make import pdf

START = datetime(2026, 1, 1, tzinfo=timezone.utc)
HTML = b"<!DOCTYPE html><title>ENET Download</title><script>u='/cdn-cgi/challenge-platform/x.js'</script>"
CHALLENGE = b"<!DOCTYPE html>\n<title>Attention Required! | Cloudflare</title>"
PDF = pdf([["Relatorio anual", "Pentágono S.A. DTVM"], ["Pentágono e Oliveira Trust"], []])
HEADER = (
    "CNPJ_Companhia;Nome_Companhia;Codigo_CVM;Data_Referencia;Categoria;Tipo;Especie;Assunto;Data_Entrega;"
    "Tipo_Apresentacao;Protocolo_Entrega;Versao;Link_Download"
)


def line(code, number, link, kind=register.REPORT_TYPE):
    return (f"00.000.000/000{code}-00;TESTE {code} S.A.;{code};2026-01-01;Dados;{kind};;{number}ª Emissão;2026-04-30;AP;"
            f"P{code}{number};1;{link}")


@pytest.fixture
def server(monkeypatch):
    """A server on this computer. `answers` maps a path to (status, body, headers); `asked` holds each request."""
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.server.asked.append((self.path, self.headers["User-Agent"]))
            status, body, headers = self.server.answers.get(self.path, (200, PDF, {}))
            self.send_response(status)
            for name, value in ({"Content-Length": str(len(body))} | headers).items():
                self.send_header(name, value)
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args):
            pass

    local = HTTPServer(("127.0.0.1", 0), Handler)
    local.asked, local.answers = [], {}
    threading.Thread(target=local.serve_forever, daemon=True).start()
    monkeypatch.setattr(fetch, "HOSTS", {"127.0.0.1"})
    yield local
    local.shutdown()
    local.server_close()


@pytest.fixture
def clock(monkeypatch):
    """A clock that moves only when the queue sleeps. `sleeps` holds each wait."""
    class Clock:
        time, sleeps = START, []

        def sleep(self, seconds):
            self.sleeps.append(seconds)
            self.time += timedelta(seconds=seconds)

    clock = Clock()
    clock.sleeps = []
    monkeypatch.setattr(fetch, "now", lambda: clock.time)
    monkeypatch.setattr(fetch.time, "sleep", clock.sleep)
    return clock


@pytest.fixture
def store(tmp_path, monkeypatch, server, clock):
    """A store with 3 reports of company 1 and 1 report of company 2, from a register file."""
    monkeypatch.setenv("TRUSTEE_CACHE", str(tmp_path / "cache"))
    (tmp_path / "universe.csv").write_text("cd_cvm\n1\n2\n3\n")
    base = f"http://127.0.0.1:{server.server_port}"
    rows = [line(1, n, f"{base}/1{n}") for n in (1, 2, 3)] + [line(2, 1, f"{base}/21")]
    rows += [line(9, 1, f"{base}/91"), line(2, 2, f"{base}/22", kind="Relatório Anual")]
    with zipfile.ZipFile(tmp_path / "ipe.zip", "w") as archive:
        archive.writestr("ipe.csv", "\n".join([HEADER, *rows]).encode("cp1252"))
    assert register.main(["list", str(tmp_path / "ipe.zip"), str(tmp_path / "store"),
                          "--universe", str(tmp_path / "universe.csv")]) == 0
    return tmp_path / "store"


def paths(server):
    return [path for path, _ in server.asked]


def states(store):
    return [row["state"] for row in fetch.read_attempts(store)]


def check(store):
    return check_fetch.main([str(store), "--universe", str(store.parent / "universe.csv")])


def test_the_register_keeps_the_trustee_reports_of_the_universe(store):
    rows = register.read_csv(store / "register.csv")
    assert [row["protocol"] for row in rows] == ["P11", "P12", "P13", "P21"]
    assert rows[0]["cnpj"] == "00.000.000/0001-00" and rows[0]["subject"] == "1ª Emissão"


def test_the_queue_takes_1_report_of_each_company_first_and_waits(store, server, clock, capsys):
    assert fetch.main([str(store)]) == 0
    assert paths(server) == ["/11", "/21", "/12", "/13"]
    assert {agent for _, agent in server.asked} == {"research-client/1.0"}
    assert clock.sleeps == [60, 60, 60]
    assert states(store) == ["fetched"] * 4
    pages = [json.loads(text) for text in (store / "pages" / "P11_1.jsonl").read_text("utf-8").splitlines()]
    assert [(page["page"], page["state"]) for page in pages] == [(1, "ok"), (2, "ok"), (3, "no_text")]
    assert (store.parent / "cache" / "P11_1.pdf").read_bytes() == PDF
    assert check(store) == 0
    assert "4 reports: 4 fetched" in capsys.readouterr().out
    assert fetch.main([str(store)]) == 0
    assert len(server.asked) == 4  # nothing is asked for again


@pytest.mark.parametrize("answer", [
    (403, CHALLENGE, {}), (403, b"no", {}), (429, b"", {}), (503, b"", {}), (200, CHALLENGE, {}),
    (200, HTML, {"cf-mitigated": "challenge"}),
])
def test_a_block_stops_the_run_and_the_next_run_waits_30_minutes(store, server, clock, answer):
    server.answers["/21"] = answer
    assert fetch.main([str(store)]) == 2
    assert paths(server) == ["/11", "/21"]
    assert states(store) == ["fetched", "blocked"]
    assert not (store / "pages" / "P21_1.jsonl").exists()
    clock.time += timedelta(minutes=29)
    assert fetch.main([str(store)]) == 2
    assert len(server.asked) == 2  # no request in the pause
    clock.time += timedelta(minutes=2)
    server.answers.clear()
    assert fetch.main([str(store)]) == 0
    assert paths(server)[2:] == ["/12", "/13", "/21"]  # the untried reports come first
    assert check(store) == 0


def test_an_html_page_is_not_kept_and_the_run_goes_on(store, server):
    server.answers["/11"] = (200, HTML, {})
    server.answers["/21"] = (200, b"%PDF-1.4 cut", {})
    assert fetch.main([str(store)]) == 0
    assert states(store) == ["not_pdf", "not_pdf", "fetched", "fetched"]
    assert fetch.read_attempts(store)[0]["first_bytes"] == "<!DOCTYPE html><"
    assert sorted(path.name for path in (store / "pages").iterdir()) == ["P12_1.jsonl", "P13_1.jsonl"]
    assert len(list((store.parent / "cache").iterdir())) == 2
    assert check(store) == 0


def test_a_pdf_with_no_text_layer_has_that_state(store, server):
    server.answers["/11"] = (200, pdf([[], []]), {})
    assert fetch.main([str(store), "--limit", "1"]) == 0
    assert states(store) == ["no_text"] and check(store) == 0


@pytest.mark.parametrize("answer", [
    (500, b"", {}), (302, b"", {"Location": "/12"}), (200, PDF[:50], {"Content-Length": "999"}),
])
def test_a_failed_request_is_recorded_and_raises(store, server, answer):
    server.answers["/11"] = answer
    with pytest.raises(RuntimeError, match="ERR_DATA_FETCH"):
        fetch.main([str(store)])
    assert states(store) == ["failed"] and paths(server) == ["/11"]


def test_another_host_is_not_asked(store, server, monkeypatch):
    monkeypatch.setattr(fetch, "HOSTS", {"www.rad.cvm.gov.br"})
    with pytest.raises(ValueError, match="not an address"):
        fetch.main([str(store)])
    assert server.asked == []


def change_attempts(store, change):
    rows = fetch.read_attempts(store)
    change(rows)
    register.write_csv(store / "attempts.csv", fetch.ATTEMPT_FIELDS, rows)


def test_the_check_finds_a_broken_store(store, capsys):
    fetch.main([str(store)])
    page = store / "pages" / "P11_1.jsonl"
    good = page.read_text("utf-8")
    page.write_text(good.replace("Relatorio", "Outro"), "utf-8")
    assert check(store) == 1 and "hash does not match the text" in capsys.readouterr().err
    page.write_text("".join(good.splitlines(True)[:2]), "utf-8")
    assert check(store) == 1 and "pages are not 1 to 3" in capsys.readouterr().err
    page.unlink()
    assert check(store) == 1 and "no such file" in capsys.readouterr().err
    page.write_text(good, "utf-8")
    (store / "pages" / "P99_1.jsonl").write_text(good, "utf-8")
    assert check(store) == 1 and "not a fetched report" in capsys.readouterr().err
    (store / "pages" / "P99_1.jsonl").unlink()
    assert check(store) == 0
    change_attempts(store, lambda rows: rows[0].update(pdf_sha256=""))
    assert check(store) == 1 and "no PDF hash" in capsys.readouterr().err


def test_the_check_finds_a_request_in_the_pause(store, server, capsys):
    fetch.main([str(store)])
    change_attempts(store, lambda rows: rows.insert(0, {**rows[0], "state": "blocked"}))
    assert check(store) == 1 and "in the pause after the block" in capsys.readouterr().err


def test_the_trustee_is_the_one_with_the_most_mentions():
    def named(*texts):
        return register.name_trustee([{"page": number, "text": text} for number, text in enumerate(texts, start=1)])

    assert named("capa", "Pentágono, Oliveira Trust", "PENTAGONO") == ("Pentágono", 2, 2)
    assert named("www.pentagonotrustee.com.br") == ("Pentágono", 1, 1)
    assert named("Trustee DTVM") == ("Trustee DTVM", 1, 1)
    assert named("VX PAVARINI") == ("Pavarini", 1, 1)
    assert named("Vórtx e Oslo") == ("other", 0, "")
    assert named("nenhum") == ("other", 0, "")


def rows_of(**counts):
    return [
        {"protocol": f"{name}{n}", "version": "1", "trustee": name}
        for name, count in counts.items() for n in range(count)
    ]


def test_the_split_gives_each_trustee_with_2_reports_both_parts():
    parts = register.split(rows_of(A=30, B=2, C=2, D=1))
    assert parts == register.split(rows_of(D=1, C=2, B=2, A=30))  # the order of the rows does not count
    assert sum(row["part"] == "gold" for row in parts) == 15
    for name in "ABC":
        assert {row["part"] for row in parts if row["trustee"] == name} == {"gold", "development"}
    assert sum(row["part"] == "gold" for row in register.split(rows_of(A=60))) == 20
    with pytest.raises(ValueError, match="only 14 of 15"):
        register.split(rows_of(A=15))


def test_the_split_is_written_once_and_checked(store, monkeypatch, capsys):
    monkeypatch.setattr(register, "MIN_GOLD", 2)
    monkeypatch.setattr(register.split, "__defaults__", (2,))
    fetch.main([str(store)])
    assert register.main(["split", str(store)]) == 0
    assert "Pentágono: 4 reports, 2 gold" in capsys.readouterr().out
    assert check(store) == 0
    with pytest.raises(FileExistsError, match="the split is fixed"):
        register.main(["split", str(store)])
    with open(store / "split.csv", encoding="utf-8", newline="") as handle:
        rows = list(csv.DictReader(handle))
    for row in rows:
        row["part"] = "development"
    register.write_csv(store / "split.csv", register.SPLIT_FIELDS, rows)
    assert check(store) == 1 and "not the split that the rule gives" in capsys.readouterr().err
