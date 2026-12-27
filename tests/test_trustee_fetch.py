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
PDF = pdf([
    ["TESTE 1 S.A. 1ª Emissão de Debêntures", "Relatorio: exercício de 2025", "Pentágono S.A. DTVM"],
    ["Pentágono e Oliveira Trust"], [],
])
HEADER = (
    "CNPJ_Companhia;Nome_Companhia;Codigo_CVM;Data_Referencia;Categoria;Tipo;Especie;Assunto;Data_Entrega;"
    "Tipo_Apresentacao;Protocolo_Entrega;Versao;Link_Download"
)


def line(code, number, link, kind=register.REPORT_TYPE):
    return (f"00.000.000/000{code}-00;TESTE {code} S.A.;{code};2026-01-01;Dados;{kind};;{number}ª Emissão;2026-04-30;"
            f"AP;P{code}{number};1;{link}")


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
    monkeypatch.setattr(fetch, "CVM_HOSTS", {"127.0.0.1"})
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
    assert (store.parent / "cache" / "cvm" / "P11_1.pdf").read_bytes() == PDF
    assert check(store) == 0
    assert "4 reports: 4 fetched" in capsys.readouterr().out
    assert fetch.main([str(store)]) == 0
    assert len(server.asked) == 4  # nothing is asked for again


@pytest.mark.parametrize("answer", [
    (403, CHALLENGE, {}), (403, b"no", {}), (429, b"", {}), (503, b"", {}), (200, CHALLENGE, {}),
    (200, HTML, {"cf-mitigated": "challenge"}), (200, b"<form><input type='password'></form>", {}),
    (200, b"<div class='g-recaptcha'></div>", {}),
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
    assert len(list((store.parent / "cache" / "cvm").iterdir())) == 2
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
    monkeypatch.setattr(fetch, "CVM_HOSTS", {"www.rad.cvm.gov.br"})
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
    assert named("www.fiduciario.com.br") == ("Trustee DTVM", 1, 1)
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


def add_addresses(store, server, monkeypatch, *addresses):
    """Write investor_pages.csv. `localhost` and 127.0.0.1 are 2 hosts here, and none is the server of CVM."""
    monkeypatch.setattr(fetch, "CVM_HOSTS", {"cvm.test"})
    rows = [
        {"protocol": name, "version": "1" * bool(name), "url": f"http://{host}:{server.server_port}{path}"}
        | {"evidence": "x"}
        for name, host, path in addresses
    ]
    register.write_csv(store / "investor_pages.csv", ["protocol", "version", "url", "evidence"], rows)


def report_pdf(title="TESTE 1 S.A. 1ª Emissão de Debêntures", year=2025):
    return pdf([[title, f"exercício de {year}", "Pentágono"]])


INVESTOR = ["--source", "investor_pages"]


def test_an_investor_page_gives_a_report_with_its_url(store, server, clock, monkeypatch, capsys):
    server.answers["/a"] = (200, report_pdf(), {})
    server.answers["/b"] = (302, b"", {"Location": "/c"})
    server.answers["/c"] = (200, report_pdf("TESTE 1 S.A. 2ª (Segunda) Emissão"), {})
    add_addresses(store, server, monkeypatch, ("P11", "localhost", "/a"), ("P12", "localhost", "/b"))
    assert fetch.main([str(store), *INVESTOR]) == 0
    assert paths(server) == ["/a", "/b", "/c"] and clock.sleeps == [10, 10]
    assert [(row["state"], row["host"]) for row in fetch.read_attempts(store)] == [("fetched", "localhost")] * 2
    assert fetch.read_attempts(store)[0]["url"].endswith("/a")
    assert check(store) == 0 and "2 fetched, 2 not_tried" in capsys.readouterr().out
    assert fetch.main([str(store), *INVESTOR]) == 0 and len(server.asked) == 3


def test_a_block_stops_only_its_host_and_for_good(store, server, monkeypatch):
    server.answers["/a"] = (403, b"no", {})
    server.answers["/c"] = (302, b"", {"Location": f"http://localhost:{server.server_port}/d"})
    add_addresses(store, server, monkeypatch, ("P11", "localhost", "/a"), ("P12", "localhost", "/b"),
                  ("P13", "127.0.0.1", "/c"))
    assert fetch.main([str(store), *INVESTOR]) == 0
    assert paths(server) == ["/a", "/c"]  # no request to the blocked host, also not by a redirect
    assert states(store) == ["blocked", "blocked"]
    assert fetch.main([str(store), *INVESTOR]) == 0 and len(server.asked) == 2
    assert check(store) == 0
    change_attempts(store, lambda rows: rows.append({**rows[0], "protocol": "P12"}))
    assert check(store) == 1


@pytest.mark.parametrize("body", [
    report_pdf("OUTRA S.A. 1ª Emissão de Debêntures"), report_pdf("TESTE 1 S.A. 2ª Emissão de Debêntures"),
    report_pdf("TESTE 1 S.A. 1ª Emissão de Notas Comerciais"), report_pdf(year=2024),
])
def test_another_document_is_not_stored(store, server, monkeypatch, body):
    server.answers["/a"] = (200, body, {})
    add_addresses(store, server, monkeypatch, ("P11", "localhost", "/a"))
    assert fetch.main([str(store), *INVESTOR]) == 0
    assert states(store) == ["other_document"] and not (store / "pages").exists() and check(store) == 0


def test_a_failed_address_does_not_stop_the_others_but_the_command_raises(store, server, monkeypatch):
    server.answers["/a"] = (404, b"", {})
    server.answers["/b"] = (200, report_pdf("TESTE 1 S.A. 2ª Emissão"), {})
    add_addresses(store, server, monkeypatch, ("P11", "localhost", "/a"), ("P12", "localhost", "/b"))
    with pytest.raises(RuntimeError, match="ERR_DATA_FETCH"):
        fetch.main([str(store), *INVESTOR])
    assert states(store) == ["failed", "fetched"]


@pytest.mark.parametrize("cvm_first", [True, False])
def test_the_pages_of_cvm_win_and_the_2_texts_are_compared(store, server, monkeypatch, capsys, cvm_first):
    server.answers["/a"] = (200, report_pdf(), {})
    if cvm_first:
        assert fetch.main([str(store), "--limit", "1"]) == 0
    add_addresses(store, server, monkeypatch, ("P11", "localhost", "/a"))
    assert fetch.main([str(store), *INVESTOR]) == 0
    monkeypatch.setattr(fetch, "CVM_HOSTS", {"127.0.0.1"})
    server.asked.clear()
    assert fetch.main([str(store)]) == 0
    if not cvm_first:  # CVM is asked for the reports with no PDF first
        assert paths(server) == ["/21", "/12", "/13", "/11"]
    assert len((store / "pages" / "P11_1.jsonl").read_text("utf-8").splitlines()) == 3
    assert check(store) == 0 and "1 reports from both sources, 0 with equal text" in capsys.readouterr().out


def test_the_kind_of_a_commercial_note_subject():
    row = {"company": "TESTE SA", "cnpj": "00", "subject": "4ª Emissão de Debêntures NC"}
    assert register.misfits(row, ["Teste S/A 4ª Emissão de Notas Comerciais, exercício de 2025"]) == []
    assert register.misfits(row, ["Teste S.A. 4ª Emissão de Debêntures, exercício de 2025"]) == ["kind"]
    assert register.misfits(row | {"subject": "Relatório Anual"}, ["Teste S.A. exercício de 2025"]) == ["issue"]
    assert register.misfits(row | {"subject": "Relatório Anual"}, ["Teste S.A. exercício de 2025"], single=True) == []


def test_the_exercise_year_can_be_in_the_title_only():
    row = {"company": "TESTE SA", "cnpj": "00", "subject": "4ª Emissão"}
    text = "RELATÓRIO ANUAL DO AGENTE FIDUCIÁRIO {} TESTE S.A. 4ª Emissão. Balanço do exercício findo em 31/12/2024"
    assert register.misfits(row, [text.format(2025)]) == []
    assert register.misfits(row, [text.format(2024)]) == ["year"]


def test_an_address_with_no_protocol_gets_the_only_open_row_that_fits(store, server, monkeypatch):
    server.answers["/a"] = (200, report_pdf("TESTE 1 S.A. 2ª Emissão"), {})
    server.answers["/b"] = (200, report_pdf("TESTE 1 S.A. 7ª Emissão"), {})
    server.answers["/c"] = (200, report_pdf("TESTE 1 S.A. 1ª Emissão"), {})
    add_addresses(store, server, monkeypatch, ("", "localhost", "/a"), ("", "localhost", "/b"),
                  ("", "localhost", "/c"), ("P11", "localhost", "/c?1"))
    server.answers["/c?1"] = server.answers["/c"]
    assert fetch.main([str(store), *INVESTOR]) == 0
    assert paths(server) == ["/c?1", "/a", "/b", "/c"]
    found = [(row["protocol"], row["state"]) for row in fetch.read_attempts(store)]
    assert found == [("P11", "fetched"), ("P12", "fetched"), ("", "other_document"), ("", "other_document")]
    first = register.read_csv(store / "investor_pages.csv")[0]
    assert first["protocol"] == "P12" and "matched from the text" in first["evidence"]
    assert check(store) == 0
    assert fetch.main([str(store), *INVESTOR]) == 0 and len(server.asked) == 4
