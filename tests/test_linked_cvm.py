"""The reader of the CVM tables on invented CSV files: what is loaded, repeated and refused, and the check."""
import json
import shutil
import zipfile
from pathlib import Path

import duckdb
import pytest

from src.linked import cvm_tables
from src.linked.build import main as build_main
from src.linked.cvm_tables import AUDITOR, CONTROL, COUNTS_NAME, DFP, FRE, OPINION, main

FIXTURES = Path(__file__).parent / "fixtures" / "linked_cvm"
ROUND1 = Path(__file__).parent / "fixtures" / "linked" / "dfp"  # Exemplo Energia, with its name in capital letters
CPF = "11144477735"


def zip_sources(sources, cache):
    cache.mkdir(exist_ok=True)
    for archive in (FRE, DFP):
        with zipfile.ZipFile(cache / archive, "w") as out:
            for path in sorted(sources.glob(f"{archive[:3]}_*.csv")):
                text = path.read_text(encoding="utf-8").replace("\n", "\r\n")
                # A fixed date, so that the same rows give the same hash.
                out.writestr(zipfile.ZipInfo(path.name), text.encode("latin1"))


@pytest.fixture
def cache(tmp_path):
    zip_sources(FIXTURES, tmp_path / "cache")
    return tmp_path / "cache"


@pytest.fixture
def store(tmp_path, cache):
    assert main([str(tmp_path / "cvm"), "--cache", str(cache)]) == 0
    return tmp_path / "cvm"


def rows(store, table):
    return [json.loads(line) for line in (store / f"{table}.jsonl").read_text(encoding="utf-8").splitlines()]


def counts(store):
    return json.loads((store / COUNTS_NAME).read_text(encoding="utf-8"))


def check(store, cache):
    return main(["--check", str(store), "--cache", str(cache), "--joined", str(ROUND1)])


def test_each_row_is_loaded_repeated_or_refused_with_a_reason(store):
    files = {
        name: [file[part] for part in ("rows", "loaded", "repeated", "refused")]
        for name, file in counts(store)["files"].items()
    }
    assert files[CONTROL] == [14, 4, {"same_as_a_row_before": 1}, {
        "child: cnpj_zeros": 1, "child: cnpj_check_digits": 1, "child: cpf": 1, "same_company": 1,
        "form_not_in_index": 1, "malformed_row": 1, "old_version": 1, "same_key_other_values": 2,
    }]
    assert files[AUDITOR] == [6, 2, {"same_as_a_row_before": 1}, {
        "auditor: cpf": 1, "auditor: cnpj_missing": 1, "old_version": 1,
    }]
    assert files[OPINION] == [9, 3, {"next_part_of_the_same_report": 3}, {
        "not_an_auditor_report": 1, "part_without_part_1": 1, "unknown_opinion": 1,
    }]


def test_a_subsidiary_has_the_filer_as_parent_and_the_document_of_the_latest_version(store):
    edges = {row["child_cnpj"]: row for row in rows(store, "company_control")}
    assert set(edges) == {"22333444000181", "33444555000181", "66777888000181", "77888999000181"}
    assert edges["77888999000181"]["stake_percent"] == "33.33333333"
    first = edges["22333444000181"]
    assert (first["parent_cnpj"], first["stake_percent"]) == ("11222333000181", "99.99")
    assert (first["source_id"], first["version"], first["row_key"]) == ("800001", 2, "800001|22333444000181")
    assert {row["source_id"] for row in rows(store, "document")} == {"800001", "800002", "700001", "700002"}


def test_a_company_that_files_has_its_index_name_and_code_and_another_has_its_printed_name(store):
    companies = {row["cnpj"]: (row["name"], row["cd_cvm"]) for row in rows(store, "company")}
    assert companies == {
        "11222333000181": ("Exemplo Energia S.A.", 99901),
        "33444555000181": ("Exemplo Comércio S.A.", 99902),
        "22333444000181": ("Exemplo Geração Ltda.", None),
        "66777888000181": ('Exemplo "Sul" Ltda.', None),
        "77888999000181": ("Exemplo Casas Decimais Ltda.", None),
    }


def test_the_parts_of_a_report_are_1_opinion_and_2_reports_of_1_filing_are_2(store):
    found = [(row["company_cnpj"], row["opinion"], row["opinion_as_printed"], row["occurrence"])
             for row in rows(store, "audit_opinion")]
    assert found == [
        ("11222333000181", "unqualified", "Sem Ressalva", 1),
        ("33444555000181", "qualified", "Com Ressalva", 1),
        ("33444555000181", "qualified", "Com Ressalva", 2),
    ]


def test_no_person_and_no_text_of_an_opinion_is_written(store):
    written = "".join(path.read_text(encoding="utf-8") for path in store.iterdir())
    assert CPF not in written and "Pessoa" not in written and "Examinamos" not in written


def test_a_company_of_round_1_and_the_same_company_here_are_1_row(store, tmp_path):
    out = tmp_path / "joined.duckdb"
    for inputs in ([ROUND1, store], [store, ROUND1]):
        assert build_main(["--inputs", *map(str, inputs), "--out", str(out), "--check"]) == 0
        with duckdb.connect(str(out), read_only=True) as con:
            found = con.execute("SELECT upper(name), cd_cvm FROM company WHERE cnpj = '11222333000181'").fetchall()
            joined = con.execute(
                "SELECT DISTINCT child_cnpj FROM covenant JOIN company_control ON parent_cnpj = company_cnpj ORDER BY 1"
            ).fetchall()
        assert found == [("EXEMPLO ENERGIA S.A.", 99901)]
        assert joined == [("22333444000181",), ("33444555000181",)]


def test_a_document_number_that_is_not_the_one_of_the_link_stops_the_run(tmp_path):
    sources = Path(shutil.copytree(FIXTURES, tmp_path / "sources"))
    index = sources / "fre_cia_aberta_2026.csv"
    index.write_text(index.read_text(encoding="utf-8").replace("Documento=800001", "Documento=5"), encoding="utf-8")
    zip_sources(sources, tmp_path / "cache")
    with pytest.raises(ValueError, match="another document number"):
        main([str(tmp_path / "cvm"), "--cache", str(tmp_path / "cache")])
    assert not (tmp_path / "cvm").exists()


def test_a_failed_download_raises_and_leaves_no_file(tmp_path, monkeypatch):
    def refuse(url, headers, timeout):
        assert headers == {"User-Agent": "research-client/1.0"}
        raise cvm_tables.requests.ConnectionError("no network")

    monkeypatch.setattr(cvm_tables.requests, "get", refuse)
    with pytest.raises(cvm_tables.requests.ConnectionError):
        main([str(tmp_path / "cvm"), "--cache", str(tmp_path / "cache")])
    assert not (tmp_path / "cvm").exists() and not list((tmp_path / "cache").iterdir())


def test_the_check_passes_with_and_without_the_cache_and_says_what_it_did_not_prove(store, cache, tmp_path, capsys):
    assert check(store, cache) == 0
    assert "not proved" not in capsys.readouterr().out
    assert check(store, tmp_path / "empty") == 0
    assert "not proved" in capsys.readouterr().out


def change_counts(store, change):
    data = counts(store)
    change(data)
    (store / COUNTS_NAME).write_text(json.dumps(data), encoding="utf-8")


def drop_last_line(path):
    path.write_bytes(b"".join(path.read_bytes().splitlines(keepends=True)[:-1]))


@pytest.mark.parametrize("damage, message", [
    (lambda store: change_counts(store, lambda c: c["files"][CONTROL]["refused"].popitem()), "and not 14 rows"),
    (lambda store: change_counts(store, lambda c: c["sources"][FRE].update(sha256="")), "no SHA-256 hash"),
    (lambda store: change_counts(store, lambda c: c["files"].pop(AUDITOR)), "not the source files"),
    (lambda store: drop_last_line(store / "service.jsonl"), "2 rows loaded, but 1"),
    (lambda store: drop_last_line(store / "company.jsonl"), "is not in the store"),
])
def test_the_check_finds_a_damaged_store_without_the_cache(store, tmp_path, capsys, damage, message):
    damage(store)
    assert check(store, tmp_path / "empty") == 1
    assert message in capsys.readouterr().out


def test_the_check_with_the_cache_finds_a_changed_value(store, cache, capsys):
    path = store / "company_control.jsonl"
    path.write_text(path.read_text(encoding="utf-8").replace('"99.99"', '"98.99"'), encoding="utf-8")
    assert check(store, cache) == 1
    assert "company_control.jsonl: not what the source files" in capsys.readouterr().out
