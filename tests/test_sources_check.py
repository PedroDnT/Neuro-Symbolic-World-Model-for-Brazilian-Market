"""The map of the sources: the check, the build and the lists, through their commands. All data here is invented."""
import json
import re
import shutil
import subprocess
import zipfile
from pathlib import Path

import pytest

from src.sources import build, check, lists
from src.sources.silo import table_names

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = ROOT / "tests" / "fixtures" / "sources"
REAL = ROOT / "store" / "sources" / "lists"
CARD = "cards/company/report.json"


@pytest.fixture
def store(tmp_path):
    return Path(shutil.copytree(FIXTURE / "store", tmp_path / "store"))


def edit(store, name, change):
    path = store / name
    content = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    change(content)
    path.write_text(json.dumps(content), encoding="utf-8")


def run(command, capsys, *args):
    code = command.main([str(word) for word in args])
    return code, capsys.readouterr().out


def failure(store, capsys, *args):
    code, out = run(check, capsys, store, *args)
    assert code == 1, out
    return out


def test_a_good_map_passes_with_its_coverage(store, capsys):
    code, out = run(check, capsys, store)
    assert code == 0, out
    assert "ipe_types: 2 entries, 1 with a card, 1 excluded, 0 missing" in out
    assert out.endswith("OK: 3 cards, 0 failures\n")


def test_an_entry_with_no_card_and_no_exclusion_fails(store, capsys):
    (store / "cards/company/exclusions.json").unlink()
    assert "ipe:minutes has no card and no exclusion" in failure(store, capsys)


def test_a_group_sees_only_its_own_part(store, capsys):
    (store / CARD).unlink()
    assert "ipe:report" in failure(store, capsys, "--group", "company")
    code, out = run(check, capsys, store, "--group", "fund")
    assert code == 0 and "ipe_types" not in out


@pytest.mark.parametrize("field", [
    "id", "name", "group", "covers", "facts", "keys", "format", "documents", "access", "terms", "silo", "opened",
    "candidate", "reason", "question", "feeds", "value", "effort"])
def test_a_missing_field_fails(store, capsys, field):
    edit(store, CARD, lambda card: card.pop(field))
    assert f"report.json: {field}: Field required" in failure(store, capsys)


@pytest.mark.parametrize("change, message", [
    (lambda c: c["silo"].update(status="unknown"), "silo.status: Input should be"),
    (lambda c: c.update(opened=[], facts=[]), "a candidate needs at least 1 opened document"),
    (lambda c: c.update(facts=[]), "a candidate needs at least 1 opened document and 1 fact"),
    (lambda c: c["facts"][0].update(url="https://example.org/other.pdf"), "a document that is not in opened"),
    (lambda c: c["facts"][0].update(column="LIMIT"), "a page (a document) or a column"),
    (lambda c: c["facts"][0].pop("page"), "a page (a document) or a column"),
    (lambda c: c["facts"][0].update(fact="moon_phase"), "uses the fact moon_phase"),
    (lambda c: c["silo"].update(status="absent", tables=[]), "says absent, but SILO-BZ has ipe:report in event"),
    (lambda c: c["silo"].update(tables=[]), "the status registered_only needs the name of a table"),
    (lambda c: c["silo"].update(tables=["ghost"]), "names the table ghost"),
    (lambda c: c.update(covers=["ipe:report", "ipe:ghost"]), "covers ipe:ghost, which is in no list"),
    (lambda c: c.update(covers=["ipe:report", "fnet:rules"]), "which belongs to the group fund"),
    (lambda c: c["terms"].update(read=True), "terms that were read need a quote"),
    (lambda c: c.update(extra=1), "extra: Extra inputs are not permitted"),
    (lambda c: c.update(id="other_name"), "must be those of the path"),
    (lambda c: c.update(reason="ask nobody@example.org"), "personal data"),
    (lambda c: c.update(reason="the CPF 000.000.000-00"), "personal data"),
])
def test_a_wrong_card_fails(store, capsys, change, message):
    edit(store, CARD, change)
    assert message in failure(store, capsys)


def test_absent_fails_when_the_named_table_exists(store, capsys):
    edit(store, "cards/other/courts.json", lambda card: card["silo"].update(tables=["event"]))
    assert "says absent, but the table event exists in SILO-BZ" in failure(store, capsys)


@pytest.mark.parametrize("name, content, message", [
    ("company/exclusions.json", {"ipe:minutes": " "}, "an exclusion needs a reason"),
    ("company/exclusions.json", {"ipe:minutes": "x", "ipe:ghost": "x"}, "ipe:ghost: not an entry of the group company"),
    ("company/exclusions.json", {"ipe:minutes": "x", "ipe:report": "x"}, "ipe:report has a card too"),
    ("fund/exclusions.json", {"ipe:minutes": "x"}, "ipe:minutes: not an entry of the group fund"),
    ("other/exclusions.json", {"other:courts": "x"}, "other:courts is a named source"),
    ("other/facts_extra.json", {"rating": {"pt": "Outro", "en": "Other"}}, "the fact exists with another text"),
    ("other/facts_extra.json", {"new": "text"}, "needs the texts pt and en"),
])
def test_a_wrong_exclusion_or_extra_fact_fails(store, capsys, name, content, message):
    (store / "cards" / name).write_text(json.dumps(content), encoding="utf-8")
    assert message in failure(store, capsys)


def test_a_group_can_add_a_fact(store, capsys):
    edit(store, "cards/company/facts_extra.json", lambda extra: extra.update(moon_phase={"pt": "Lua", "en": "Moon"}))
    edit(store, CARD, lambda card: card["facts"][0].update(fact="moon_phase"))
    assert run(check, capsys, store)[0] == 0


def test_a_repeated_name_a_broken_file_and_an_unknown_group_fail(store, capsys):
    (store / "cards/fund/exclusions.json").write_text('{"fnet:rules": "a", "fnet:rules": "b"}', encoding="utf-8")
    (store / "cards/other/broken.json").write_text("{", encoding="utf-8")
    (store / "cards/funds").mkdir()
    out = failure(store, capsys)
    assert "a name is there 2 times" in out and "broken.json" in out and "not a directory of a group" in out


def test_a_damaged_list_is_not_a_result(store, capsys):
    (store / "lists/silo_tables.json").unlink()
    assert run(check, capsys, store)[0] == 2
    assert run(build, capsys, store)[0] == 2


def test_the_build_writes_the_grid_and_leaves_the_prose(store, capsys):
    assert run(build, capsys, store, "--check")[0] == 1
    assert not (store / "facts.csv").exists()
    assert run(build, capsys, store)[0] == 0
    page = store / "README.md"
    page.write_text("Prosa antes.\n" + page.read_text(encoding="utf-8") + "Prosa depois.\n", encoding="utf-8")
    assert run(build, capsys, store, "--check")[0] == 0
    grid = (store / "facts.csv").read_text(encoding="utf-8").splitlines()
    assert grid[1].startswith("covenant_limit,Limite,report,Invented report,company,registered_only,yes,open,5,,")
    assert "[p. 5](<https://example.org/report.pdf>)" in page.read_text(encoding="utf-8")
    assert "| Rating | nenhuma fonte aberta |" in page.read_text(encoding="utf-8")

    edit(store, CARD, lambda card: card["facts"][0].update(page=6))
    code, out = run(build, capsys, store, "--check")
    assert code == 1 and "facts.csv: not equal" in out and "README.md: not equal" in out
    assert run(build, capsys, store)[0] == 0
    text = page.read_text(encoding="utf-8")
    assert "[p. 6]" in text and text.startswith("Prosa antes.\n") and text.endswith("Prosa depois.\n")


def test_the_queue_puts_value_first_and_then_effort(store, capsys):
    def candidate(card):
        report = json.loads((store / CARD).read_text(encoding="utf-8"))
        card.update(candidate=True, facts=report["facts"], opened=report["opened"])
        card["value"]["score"], card["effort"]["score"] = 3, 1

    edit(store, "cards/other/courts.json", candidate)
    run(build, capsys, store)
    text = (store / "README.md").read_text(encoding="utf-8")
    assert text.index("| 1 | Invented courts |") < text.index("| 2 | Invented report |")


@pytest.mark.parametrize("damage", [
    lambda text: text.replace("<!-- table:facts -->", ""), lambda text: text.replace("<!-- end:facts -->", ""),
    lambda text: text + "<!-- table:facts -->\n<!-- end:facts -->\n"])
def test_the_build_needs_every_marker_1_time(store, capsys, damage):
    run(build, capsys, store)
    page = store / "README.md"
    page.write_text(damage(page.read_text(encoding="utf-8")), encoding="utf-8")
    before = page.read_bytes()
    code, out = run(build, capsys, store)
    assert code == 1 and "README.md needs" in out and page.read_bytes() == before


def test_the_build_refuses_a_wrong_card(store, capsys):
    edit(store, CARD, lambda card: card["silo"].update(tables=["ghost"]))
    assert run(build, capsys, store)[0] == 1
    assert not (store / "facts.csv").exists()


# --- the lists ---------------------------------------------------------------------------------------


def test_the_tables_of_silo_follow_a_rename_and_ignore_comments_and_partitions():
    assert table_names([
        "-- CREATE TABLE ghost (\nCREATE TABLE IF NOT EXISTS public.first (id int);\nCREATE TABLE second (id int);",
        "CREATE TABLE first_2026 PARTITION OF first FOR VALUES FROM (1) TO (2);",
        "ALTER TABLE second RENAME TO third;\nDROP TABLE IF EXISTS first;",
    ]) == ["third"]


@pytest.fixture
def cache(tmp_path, monkeypatch):
    cache = tmp_path / "cache"
    cache.mkdir()
    (cache / "package_list.json").write_text(json.dumps({"success": True, "result": ["fi-doc-x", "auditor-x"]}))
    header = "Categoria;Tipo;Especie;Codigo_CVM;Protocolo_Entrega;Data_Entrega;Link_Download\n"
    with zipfile.ZipFile(cache / "ipe_cia_aberta_2026.zip", "w") as archive:
        archive.writestr("ipe_cia_aberta_2026.csv", (
            header + 'Assembleia;"AGE;Ata;1;P1;2026-01-02;l1\nAssembleia;"AGE;Ata;1;P1;2026-01-02;l1\n'
            "Relatório;;;2;;2026-01-03;l2\n").encode("cp1252"))
    with zipfile.ZipFile(cache / "fre_cia_aberta_2026.zip", "w") as archive:
        archive.writestr("fre_cia_aberta_auditor_2026.csv", "CNPJ_Companhia;Auditor\n1;a\n1;b\n")
    (cache / "fnet_certificados.html").write_text(
        '<select id="categoriaDocumento" name="x"><option value="0">Todos</option>'
        '<option value="5"  >Regulamento</option><option value="17"  >Termo de  Securitização</option></select>',
        encoding="utf-8")
    (tmp_path / "lists").mkdir()
    (tmp_path / "lists/fnet_register_counts.json").write_text(json.dumps({
        "delivered_from": "2026-01-01", "delivered_to": "2026-01-31", "rows": [
            {"category": "Regulamento", "type": "", "documents": 3},
            {"category": "Aviso", "type": "Rendimentos e Amortizações", "documents": 2}]}), encoding="utf-8")
    silo = cache / "SILO-BZ"
    (silo / "src/store/migrations").mkdir(parents=True)
    (silo / "src/store/schema.sql").write_text(
        "".join(f"CREATE TABLE {name} (id int);\n" for name in (
            "cia_event", "fnet_document", "fnet_document_body", "fnet_document_diff", "fnet_distribution",
            "fnet_distribution_body")))
    (silo / "src/store/migrations/01_a.sql").write_text("SELECT 1;\n")
    who = ["-c", "user.name=t", "-c", "user.email=t@example.org", "-c", "commit.gpgsign=false"]
    for words in (["init", "-q"], ["add", "."], [*who, "commit", "-q", "-m", "x"]):
        subprocess.run(["git", "-C", str(silo), *words], check=True)
    monkeypatch.setattr(lists, "READS", {})
    return cache


def test_the_lists_are_counted_from_the_files(tmp_path, cache, capsys):
    out = tmp_path / "lists"
    assert run(lists, capsys, out, "--cache", cache)[0] == 0
    content = {path.stem: json.loads(path.read_text(encoding="utf-8")) for path in out.glob("*.json")}
    assert {entry["id"]: entry["group"] for entry in content["cvm_datasets"]["entries"]} == {
        "cvm:auditor-x": "company", "cvm:fi-doc-x": "fund"}
    meeting, report = content["ipe_types"]["entries"]
    assert (meeting["id"], meeting["documents"], meeting["species"]) == ("ipe:assembleia/age", 1, {"Ata": 1})
    assert (report["id"], report["documents_with_protocol"], report["silo_tables"]) == ("ipe:relatorio", 0, [])
    assert content["fre_tables"]["entries"][0]["rows"] == 2
    assert [(entry["id"], entry["category_id"], entry["documents"], len(entry["silo_tables"]))
            for entry in content["fnet_types"]["entries"]] == [
        ("fnet:aviso/rendimentos_e_amortizacoes", None, 2, 3), ("fnet:regulamento", 5, 3, 1),
        ("fnet:termo_de_securitizacao", 17, None, 0)]
    assert len(content["silo_tables"]["commit"]) == 40


@pytest.mark.parametrize("name, text", [
    ("package_list.json", '{"success": false}'), ("fnet_certificados.html", "<html>refused</html>"),
    ("ipe_cia_aberta_2026.zip", "not a zip"), ("fre_cia_aberta_2026.zip", None)])
def test_a_bad_file_writes_no_list(tmp_path, cache, name, text):
    (cache / name).unlink()
    if text is not None:
        (cache / name).write_text(text)
    out = tmp_path / "lists"
    assert lists.main([str(out), "--cache", str(cache)]) == 1
    assert [path.name for path in out.iterdir()] == ["fnet_register_counts.json"]


# --- the committed files -----------------------------------------------------------------------------


def test_the_example_of_the_guide_is_a_good_card(tmp_path, capsys):
    guide = (REAL / "HOW_TO_WRITE_A_CARD.md").read_text(encoding="utf-8")
    example = re.search(r"## A full example.*?```json\n(.*?)```", guide, re.DOTALL)[1]
    shutil.copytree(REAL, tmp_path / "lists")
    (tmp_path / "cards/company").mkdir(parents=True)
    (tmp_path / "cards/company/trustee_annual_report.json").write_text(example, encoding="utf-8")
    assert "trustee_annual_report.json" not in failure(tmp_path, capsys)
    assert run(build, capsys, tmp_path)[0] == 0


def test_the_committed_lists_have_no_double_entry_and_only_known_tables():
    names = ("cvm_datasets", "ipe_types", "fre_tables", "fnet_types", "named_sources")
    entries = [
        entry for name in names for entry in json.loads((REAL / f"{name}.json").read_text(encoding="utf-8"))["entries"]]
    tables = set(json.loads((REAL / "silo_tables.json").read_text(encoding="utf-8"))["tables"])
    assert len({entry["id"] for entry in entries}) == len(entries)
    assert {entry["group"] for entry in entries} == {"company", "fund", "other"}
    assert {table for entry in entries for table in entry["silo_tables"]} <= tables
