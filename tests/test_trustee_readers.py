"""The readers of the trustee reports, through the command. Invented companies and numbers in the real layouts."""
import csv
import json
from pathlib import Path

import duckdb
import pytest

from src.linked.build import build
from src.pages.store import text_hash
from src.trustee import read

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests/fixtures/trustee"
ISSUER = "11222333000181"
NAMES = {"pentagono": "Pentágono", "oliveira_trust": "Oliveira Trust", "vortx": "Vórtx", "trustee_dtvm": "Trustee DTVM"}


def make_store(path, reports):
    """A store with 1 report for each (key, trustee, part, text). A text of None has no page file."""
    (path / "pages").mkdir(parents=True)
    tables = {"register": [], "trustees": [], "split": []}
    for key, trustee, part, text in reports:
        protocol, version = key.rsplit("_", 1)
        same = {"protocol": protocol, "version": version}
        tables["register"].append(same | {"company": "EXEMPLO ENERGIA S.A.", "cd_cvm": "99999", "cnpj": ISSUER,
                                          "delivered": "2026-04-30", "link": "https://example.com/1.pdf"})
        tables["trustees"].append(same | {"trustee": trustee})
        tables["split"].append(same | {"trustee": trustee, "part": part})
        if text is not None:
            pages = [page.replace("\n", "\r\n") for page in text.split("=== page\n")]
            lines = [json.dumps({"page": number, "text": page, "text_sha256": text_hash(page), "pdf_sha256": "a" * 64})
                     for number, page in enumerate(pages, start=1)]
            (path / "pages" / f"{key}.jsonl").write_text("\n".join(lines) + "\n", encoding="utf-8")
    for name, rows in tables.items():
        with open(path / f"{name}.csv", "w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, list(rows[0]))
            writer.writeheader()
            writer.writerows(rows)
    return path


def run(tmp_path, reports, *more):
    """The exit code of the command, and the rows of each table."""
    store, out = make_store(tmp_path / "store", reports), tmp_path / "out"
    code = read.main([str(store), "--out", str(out), *more])
    return code, {path.stem: rows_of(path) for path in out.glob("*.jsonl")}


def rows_of(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def one(tmp_path, name, text=None):
    code, rows = run(tmp_path, [("P1_1", NAMES[name], "development", text or fixture(name))])
    assert code == 0
    return rows


def fixture(name):
    return (FIXTURES / f"{name}.txt").read_text(encoding="utf-8")


def instruments(rows):
    fields = ("asset_code", "isin", "issue", "series", "page")
    return [tuple(row[field] for field in fields) for row in rows["instrument"]]


def covenants(rows):
    fields = ("asset_code", "state", "metric", "comparator", "limit_value", "level", "level_unit", "period_end",
              "result_as_printed", "index_owner")
    return [(*(row[field] for field in fields), row.get("page")) for row in rows["covenant_test"]]


def ratings(rows):
    fields = ("asset_code", "company_cnpj", "state", "grade", "agency_name", "rating_date")
    return [(*(row[field] for field in fields), row.get("page")) for row in rows["rating_claim"]]


def none(code, state, page=None):
    return (code, state, *[None] * 8, page)


def test_pentagono(tmp_path):
    rows = one(tmp_path, "pentagono")
    assert instruments(rows) == [
        ("EXMP14", None, "4", "1", 2), ("EXMP24", None, "4", "2", 2), ("EXMP15", None, "5", "1", 7),
        ("EXMP16", None, "6", "1", 9),
    ]
    debt, cover = "net_debt_to_ebitda", "ebitda_to_interest"
    table = [
        ("read", debt, "<=", 3.75, 2.41, "times", "2025-06-30", "Atendido", "issuer", 3),
        ("read", debt, "<=", 3.75, -0.52, "times", "2025-09-30", "Atendido", "issuer", 3),
        ("read", debt, "<=", 3.75, 3.98, "times", "2025-12-31", "Não Atendido", "issuer", 4),
        ("read", cover, ">=", 1.25, 4.1, "times", "2025-03-31", "Atendido", "issuer", 4),
        ("read", cover, ">=", 1.25, 4.2, "times", "2025-06-30", "Atendido", "issuer", 4),
        ("read", cover, ">=", 1.25, 4.3, "times", "2025-09-30", "Atendido", "issuer", 4),
        ("not_received", cover, ">=", 1.25, None, "times", "2025-12-31", None, "issuer", 4),
        ("read", "equity", ">=", 1500000, 2750000.5, "reais", "2025-06-30", "Atendido", "guarantor", 4),
        ("read", "equity", ">=", 1500000, 2800000, "reais", "2025-12-31", "Atendido", "guarantor", 4),
    ]
    assert covenants(rows) == [
        *(("EXMP14", *row) for row in table), *(("EXMP24", *row) for row in table),
        none("EXMP15", "not_in_document"), none("EXMP16", "no_covenant", 9),
    ]
    assert ratings(rows) == [
        ("EXMP14", None, "read", "AA+(bra)", "Fitch Ratings", None, 2),
        ("EXMP24", None, "no_rating", None, None, None, 3),
        ("EXMP15", None, "not_stated", None, None, None, None),
        ("EXMP16", None, "read", "AA.br", "Moody's", None, 9),
    ]
    first = rows["covenant_test"][0]
    assert first["metric_as_written"] == "Dívida Líquida/ EBITDA Ajustado"
    assert first["quote"] == "Dívida Líquida/ EBITDA Ajustado* N/A Limite<=3,75 Apurado=2,41 Atendido"
    assert first["breach_condition"] == (
        "O não atendimento do índice por 2 trimestres seguidos será considerado um Evento de Inadimplemento, "
        "conforme previsto na Escritura de Emissão.")
    assert rows["covenant_test"][3]["breach_condition"] is None
    assert [(row["asset_code"], row["provider_name"], row["reference_date"]) for row in rows["service"]] == [
        (code, "Pentágono", "2025-12-31") for code in ("EXMP14", "EXMP24", "EXMP15", "EXMP16")]
    # The issuer is the company of the register, not the CNPJ of the text.
    assert {row["issuer_cnpj"] for row in rows["instrument"]} == {ISSUER}


def test_oliveira_trust(tmp_path):
    rows = one(tmp_path, "oliveira_trust")
    assert instruments(rows) == [
        ("EXMP17", "BREXMPDBS071", "7", "1", 1), ("EXMP27", None, "7", "2", 1), ("EXMP18", None, "8", "1", 4)]
    test = ("read", "net_debt_to_ebitda", "<=", 3.25, 2.15, "times", "2025-12-31", "Ok", "issuer", 3)
    assert covenants(rows) == [("EXMP17", *test), ("EXMP27", *test), none("EXMP18", "no_covenant", 4)]
    assert ratings(rows) == [
        ("EXMP17", None, "read", "A-", "Fitch Ratings", "2025-06-09", 2),
        ("EXMP27", None, "no_rating", None, None, None, 2),
        (None, ISSUER, "read", "brA+", "S&P Global Ratings", "2025-07-16", 4),
        ("EXMP18", None, "read", "brA", "S&P Global Ratings", "2025-07-16", 4),
    ]


def test_vortx(tmp_path):
    rows = one(tmp_path, "vortx")
    assert instruments(rows) == [
        ("EXMP12", "BREXMPDBS022", "2", "1", 3), ("EXMP22", "BREXMPDBS030", "2", "2", 4), (None, None, "3", "1", 5)]
    assert covenants(rows) == [none(code, "not_in_document") for code in ("EXMP12", "EXMP22", None)]
    assert ratings(rows) == [
        ("EXMP12", None, "no_rating", None, None, None, 3),
        ("EXMP22", None, "unknown_layout", None, None, None, None),
        (None, ISSUER, "not_stated", None, None, None, None),
    ]


def test_trustee_dtvm(tmp_path):
    rows = one(tmp_path, "trustee_dtvm")
    assert instruments(rows) == [("EXMP11", "BREXMPDBS006", "1", "1", 2), ("EXMP21", "BREXMPDBS014", "1", "2", 2)]
    ends = ("2025-03-31", "2025-06-30", "2025-09-30", "2025-12-31")
    table = [
        ("read", metric, sign, limit, level, unit, end, None, "issuer", 3)
        for metric, sign, limit, unit, levels in (
            ("net_debt_to_ebitda", "<=", 2.5, "times", (1.2, 1.3, 1.4, 1.5)),
            ("other", ">=", 75, "percent", (90, 80, 70, 60)))
        for end, level in zip(ends, levels)
    ]
    assert covenants(rows) == [(code, *row) for code in ("EXMP11", "EXMP21") for row in table]
    assert rows["covenant_test"][4]["metric_as_written"] == "Receita Período 1 / Receita Período 2"
    assert ratings(rows) == [
        (code, None, "read", "brAA+", "S&P Ratings", "2025-06-30", 3) for code in ("EXMP11", "EXMP21")]


@pytest.mark.parametrize("trustee", ["GDC", "other", *NAMES.values()])
def test_an_unknown_layout_gives_a_state_and_no_fact(tmp_path, trustee):
    text = "Relatório do agente\n1ª Emissão de Debêntures\nCódigo EXMP11\nDívida Líquida/EBITDA <= 3,5 2,0\n"
    code, rows = run(tmp_path, [("P1_1", trustee, "development", text)])
    assert code == 0
    assert rows["instrument"] == rows["service"] == []
    assert covenants(rows) == [none(None, "unknown_layout")]
    assert ratings(rows) == [(None, ISSUER, "unknown_layout", None, None, None, None)]
    assert len(rows["document"]) == 1


@pytest.mark.parametrize("name, old, new", [
    ("pentagono", "Limite=>1,25\nApurado=4,20\nAtendido\n", ""),  # an empty cell does not show in the text
    ("pentagono", "Limite=>1,25\nApurado=4,20\nAtendido\n", "Limite=>1,25\nApurado=4,20\nEm análise\n"),
    ("pentagono", "Ajustado* N/A\n", "Ajustado*\n"),
    ("pentagono", "SETEMBRO DEZEMBRO**", "SETEMBRO"),
    ("pentagono", "Exemplo Garantia S.A.\nÍNDICE", "2ª SÉRIE\nÍNDICE"),
    ("pentagono", "Apurado=R$ 2.800.000,00\nAtendido\n", "Apurado=R$ 2.800.000,00\nAtendido\nLiquidez Corrente\n"),
    ("oliveira_trust", "2,150\n<=3,250\n", "2,150\n"),
    ("oliveira_trust", "Ok\n", "Ok\nEBITDA/Juros\nLimite \nResultado \n"),
    ("trustee_dtvm", "1,20 1,30 1,40 1,50", "1,20 1,30 1,40"),
    ("trustee_dtvm", "3 Receita Período 1 900 800 700 600\n", "3 Receita Período 1 900 800 600\n"),
])
def test_a_table_that_does_not_add_up_is_refused_whole(tmp_path, name, old, new):
    text = fixture(name)
    assert text.count(old) == 1
    rows = one(tmp_path, name, text.replace(old, new))
    # The first report of each fixture has 2 series.
    assert [row["state"] for row in rows["covenant_test"][:2]] == ["unknown_layout"] * 2
    assert not [row for row in rows["covenant_test"] if row["state"] == "read"]
    assert rows["instrument"]


def test_series_and_codes_that_do_not_fit_are_refused(tmp_path):
    text = fixture("oliveira_trust").replace("EXMP17 EXMP27", "EXMP17")
    assert one(tmp_path, "oliveira_trust", text)["instrument"] == []


def test_the_store_takes_the_files_and_keeps_the_evidence_of_2_versions(tmp_path):
    text = fixture("pentagono")
    code, rows = run(tmp_path, [(key, "Pentágono", "development", text) for key in ("P1_1", "P1_2")])
    assert code == 0 and len(rows["instrument"]) == 8
    report = build([tmp_path / "out"], tmp_path / "x.duckdb", check=True)
    assert not report.refusals
    with duckdb.connect(str(tmp_path / "x.duckdb")) as con:
        assert con.execute("SELECT count(*) FROM instrument").fetchone() == (4,)
        assert con.execute("SELECT version, count(*) FROM covenant_test GROUP BY 1 ORDER BY 1").fetchall() == [
            (1, 20), (2, 20)]


def test_a_code_that_the_store_refuses_is_written_and_counted(tmp_path, capsys):
    rows = one(tmp_path, "vortx", fixture("vortx").replace("EXMP12", "NC0000000001"))
    assert rows["instrument"][0]["asset_code"] == "NC0000000001"
    assert "instrument: 3, 2 that the store refuses for the asset code" in capsys.readouterr().out


def test_a_quote_that_is_not_on_its_page_stops_the_command(tmp_path, monkeypatch, capsys):
    row = ("instrument", {"asset_code": "EXMP11", "isin": None, "issue": "1", "series": "1", "page": 1, "quote": "não"})
    fake = lambda pages: (2025, [row])  # noqa: E731
    fake.__module__ = "readers.pentagono"
    monkeypatch.setitem(read.READERS, "Pentágono", fake)
    code, rows = run(tmp_path, [("P1_1", "Pentágono", "development", "texto\n")])
    assert code == 1 and rows == {}
    assert "not on page 1" in capsys.readouterr().err


def test_a_missing_page_file_is_an_error_outside_the_chosen_part(tmp_path, capsys):
    reports = [("P1_1", "Vórtx", "development", fixture("vortx")), ("P2_1", "Vórtx", "gold", None)]
    code, rows = run(tmp_path / "all", reports)
    assert code == 1 and rows == {}
    assert "P2_1.jsonl is missing" in capsys.readouterr().err
    code, rows = run(tmp_path / "part", reports, "--part", "development")
    assert code == 0 and [row["source_id"] for row in rows["document"]] == ["P1"]
    keys = tmp_path / "keys.txt"
    keys.write_text("P1_1\tVórtx\n", encoding="utf-8")
    code, rows = run(tmp_path / "keys", reports, "--keys", str(keys))
    assert code == 0 and [row["source_id"] for row in rows["document"]] == ["P1"]


def test_the_committed_facts_are_those_of_a_new_run(tmp_path):
    assert read.main([str(ROOT / "store/trustee"), "--part", "development", "--out", str(tmp_path)]) == 0
    committed = ROOT / "store/linked/trustee"
    assert {path.name: path.read_bytes() for path in tmp_path.iterdir()} == {
        path.name: path.read_bytes() for path in committed.iterdir()}
