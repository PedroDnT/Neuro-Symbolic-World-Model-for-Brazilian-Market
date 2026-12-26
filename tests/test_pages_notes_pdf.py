"""The notes PDF of a package, the page locator, the page store and its check. No download."""
import json

import pypdfium2 as pdfium
import pytest
import requests
from defusedxml import DefusedXmlException

from src.pages import cache, check, collect
from src.pages.locate import locate, page_hits
from src.pages.packages import NoNotesPdf, notes_pdf, package_path
from src.pages.pictures import cover, is_picture_page
from src.pages.store import read_index, read_pages
from tests.fixtures.pages.make import COVENANTS, DEBT_PAGE, NOTES, PROSE, SCHEDULE, package, pdf

RELEASE = ("1653", "Notas Explicativas.pdf", pdf([["Release de resultados"]]))
COMPANY = {
    "cd_cvm": 1, "name": "TESTE S.A.", "id_doc": "77", "version": 1, "received": "2026-03-01",
    "reference_date": "2025-12-31", "link": "http://www.rad.cvm.gov.br/x",
}


@pytest.fixture(autouse=True)
def _cache(tmp_path, monkeypatch):
    monkeypatch.setenv("ROUND1_CACHE", str(tmp_path / "cache"))

    def offline(*args, **kwargs):
        raise requests.ConnectionError("no network in tests")

    monkeypatch.setattr(cache.requests, "get", offline)
    monkeypatch.setattr(cache.time, "sleep", lambda seconds: None)


def test_the_notes_are_decoded_from_the_xml_and_open_in_pdfium(tmp_path):
    filed = pdf(NOTES)
    path = package(tmp_path / "p.zip", [RELEASE, ("412", "DFP 2025.pdf", filed)])
    notes = notes_pdf(path, tmp_path / "notes.pdf")
    assert notes.path.read_bytes() == filed
    assert notes.names == ["DFP 2025.pdf"]  # the group decides, not the file name
    assert notes.chosen_by == "group 412, content confirmed"
    document = pdfium.PdfDocument(notes.path)
    assert len(document) == len(notes.pages) == len(NOTES)
    document.close()
    assert "Empréstimos e financiamentos" in notes.pages[1]


def test_notes_in_two_attachments_are_joined_in_file_order(tmp_path):
    path = package(tmp_path / "p.zip", [("412", "a.pdf", pdf([PROSE])), RELEASE, ("412", "b.pdf", pdf([DEBT_PAGE]))])
    notes = notes_pdf(path, tmp_path / "notes.pdf")
    assert notes.names == ["a.pdf", "b.pdf"] and "2 attachments joined" in notes.chosen_by
    assert "Contexto" in notes.pages[0] and "Debêntures" in notes.pages[1]


def test_a_package_without_notes_is_reported_and_the_full_pdf_is_not_used(tmp_path):
    path = package(tmp_path / "p.zip", [RELEASE])
    with pytest.raises(NoNotesPdf, match="1653: Notas Explicativas.pdf"):
        notes_pdf(path, tmp_path / "notes.pdf")
    assert not (tmp_path / "notes.pdf").exists()


def test_a_notes_attachment_that_does_not_open_is_reported(tmp_path):
    path = package(tmp_path / "p.zip", [("412", "bad.pdf", b"not a pdf")])
    with pytest.raises(NoNotesPdf, match="does not open"):
        notes_pdf(path, tmp_path / "notes.pdf")


def test_an_xml_with_entities_is_refused(tmp_path):
    path = package(tmp_path / "p.zip", [RELEASE], prolog='<!DOCTYPE Dados [<!ENTITY a "aaaa">]>')
    with pytest.raises(DefusedXmlException):
        notes_pdf(path, tmp_path / "notes.pdf")


def test_each_rule_of_the_locator():
    assert page_hits("\n".join(PROSE), 2025) == []
    assert page_hits("\n".join(DEBT_PAGE), 2025) == ["debt"]
    assert page_hits("\n".join(SCHEDULE), 2025) == ["maturity"]
    assert page_hits("\n".join(COVENANTS), 2025) == ["covenant"]
    assert page_hits("Financiamentos: 1 a 2 anos 5; acima de 5 anos 9", 2025) == ["maturity"]
    assert page_hits("Vencimento dos empréstimos em 2024, 2025 e 2026", 2025) == []


def test_the_page_after_a_hit_is_kept_but_not_a_page_without_text():
    hit, prose = "Vencimento antecipado", "Texto"
    assert locate([prose, hit, prose, prose, prose], 2025) == {2: ["covenant"], 3: ["next"]}
    assert locate([hit, " \r\n", prose], 2025) == {1: ["covenant"]}


def collected(tmp_path, attachments):
    package(package_path(1, "77"), attachments)
    rows = collect.collect([COMPANY], tmp_path / "pages")
    universe = tmp_path / "universe.csv"
    universe.write_text("cd_cvm,id_doc,version,received\n1,77,1,2026-03-01\n")
    return rows[0], [str(tmp_path / "pages"), "--universe", str(universe)]


def test_collect_writes_located_pages_that_pass_the_check(tmp_path):
    row, arguments = collected(tmp_path, [("412", "n.pdf", pdf(NOTES))])
    records = read_pages(tmp_path / "pages" / "1.jsonl")
    assert (row["status"], row["pages_total"], row["pages_located"]) == ("ok", 7, 4)
    assert [record["page"] for record in records] == [2, 3, 4, 5]
    assert {"cd_cvm", "id_doc", "version", "received", "page", "text", "text_sha256"} <= set(records[0])
    assert check.main(arguments) == 0


@pytest.mark.parametrize("attachments, status", [
    ([RELEASE], "no_notes_pdf"),
    ([("412", "n.pdf", pdf([[], []]))], "no_text"),
    ([("412", "n.pdf", pdf([PROSE]))], "no_located_page"),
])
def test_a_company_with_no_page_has_an_empty_file_and_a_reason(tmp_path, attachments, status):
    row, arguments = collected(tmp_path, attachments)
    assert row["status"] == status and row["reason"]
    assert (tmp_path / "pages" / "1.jsonl").read_text() == ""
    assert check.main(arguments) == 0
    index = tmp_path / "pages" / "index.csv"
    index.write_text(index.read_text().replace(row["reason"], ""))
    assert check.main(arguments) == 1


def test_a_failed_download_is_recorded_and_never_deletes_stored_pages(tmp_path):
    pages = tmp_path / "pages"
    assert collect.collect([COMPANY], pages)[0]["status"] == "download_failed"
    assert "no network in tests" in read_index(pages)[1]["reason"]
    collected(tmp_path, [("412", "n.pdf", pdf(NOTES))])
    package_path(1, "77").unlink()
    before = (pages / "1.jsonl").read_bytes()
    assert collect.collect([COMPANY], pages)[0]["status"] == "ok"
    assert (pages / "1.jsonl").read_bytes() == before


@pytest.mark.parametrize("change", [
    {"text": "another text"}, {"text_sha256": "0" * 64}, {"page": "2"}, {"cd_cvm": 2}, {"received": None},
])
def test_the_check_finds_a_changed_record(tmp_path, change):
    _, arguments = collected(tmp_path, [("412", "n.pdf", pdf(NOTES))])
    path = tmp_path / "pages" / "1.jsonl"
    first, *rest = path.read_text(encoding="utf-8").splitlines(keepends=True)
    path.write_text(json.dumps(json.loads(first) | change) + "\n" + "".join(rest), encoding="utf-8")
    assert check.main(arguments[:1]) == 1


def test_the_check_finds_a_missing_file_a_missing_page_and_an_empty_store(tmp_path):
    _, arguments = collected(tmp_path, [("412", "n.pdf", pdf(NOTES))])
    path = tmp_path / "pages" / "1.jsonl"
    path.write_text("".join(path.read_text(encoding="utf-8").splitlines(keepends=True)[:-1]), encoding="utf-8")
    assert check.main(arguments[:1]) == 0 and check.main(arguments) == 1
    path.unlink()
    assert check.main(arguments) == check.main(arguments[:1]) == 1


def test_only_cvm_hosts_are_asked_and_a_refusal_is_not_retried(tmp_path, monkeypatch):
    with pytest.raises(ValueError, match="not a CVM address"):
        cache.fetch("https://example.com/a.zip", tmp_path / "a.zip")
    asked = []

    class Refused:
        headers: dict = {}
        status_code = 403
        def __enter__(self): return self
        def __exit__(self, *args): return False
        def raise_for_status(self): raise requests.HTTPError("403", response=self)

    monkeypatch.setattr(cache.requests, "get", lambda url, **kwargs: asked.append(url) or Refused())
    with pytest.raises(RuntimeError, match="ERR_DATA_FETCH"):
        cache.fetch("http://www.rad.cvm.gov.br/x", tmp_path / "a.zip")
    assert asked == ["https://www.rad.cvm.gov.br/x"] and not (tmp_path / "a.zip").exists()


PAGE = (0, 0, 100, 100)


def test_the_cover_counts_an_area_under_two_pictures_once_and_only_on_the_page():
    assert cover([], PAGE) == 0
    assert cover([(0, 0, 50, 50), (25, 25, 75, 75)], PAGE) == pytest.approx(0.4375)
    assert cover([(0, 0, 10, 100), (0, 0, 10, 100), (90, 0, 200, 100)], PAGE) == pytest.approx(0.2)


@pytest.mark.parametrize("text, boxes, expected", [
    ("Consolidado", [(0, 0, 40, 50)], True),
    ("Consolidado", [(0, 0, 40, 49)], False),
    ("Consolidado", [(0, 0, 40, 30), (0, 60, 40, 90)], True),
    ("1.234 1.234.567 10.000 2.000", [(0, 0, 40, 50)], True),
    ("1.234 1.234.567 10.000 2.000 3.000", [(0, 0, 40, 50)], False),
    ("a" * 1999, [(0, 0, 40, 50)], True),
    ("a" * 2000, [(0, 0, 40, 50)], False),
    ("a" * 500, [PAGE], False),  # a background under real text
    ("a" * 500, [PAGE, (0, 0, 40, 50)], True),  # a background and a table
    ("a" * 499, [PAGE], True),  # it can be a scan
])
def test_the_rule_for_a_picture_page(text, boxes, expected):
    assert is_picture_page(text, boxes, PAGE) is expected


def test_collect_records_the_stored_pages_whose_table_is_a_picture(tmp_path):
    table = (20, 20, 200, 100)
    pictures = {3: [table], 4: [(0, 0, 60, 60)], 5: [table], 7: [table]}  # page 7 is not stored
    row, arguments = collected(tmp_path, [("412", "n.pdf", pdf(NOTES, pictures))])
    assert row["picture_pages"] == "3 5"
    assert read_index(tmp_path / "pages")[1]["picture_pages"] == "3 5"
    assert check.main(arguments) == 0
    index = tmp_path / "pages" / "index.csv"
    index.write_text(index.read_text().replace("3 5", "3 7"))
    assert check.main(arguments) == 1
