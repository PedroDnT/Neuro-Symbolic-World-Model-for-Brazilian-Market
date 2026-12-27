"""The questions command on an invented store: 1 issuer, 1 debenture with 1 covenant test, and its auditor."""
import json

import pytest

from src.trustee import questions

ISSUER = "11222333000181"
SQL = ["SELECT c.name AS issuer, t.limit_value AS limit_value, t.period_end, s.source_file",
       "FROM covenant_test t JOIN instrument i USING (asset_code) JOIN company c ON c.cnpj = i.issuer_cnpj",
       "JOIN service s ON s.company_cnpj = c.cnpj AND s.role = 'auditor'"]
ROW = {"issuer": "EXEMPLO ENERGIA S.A.", "limit_value": "3.5", "period_end": "2025-12-31", "source_file": "aud.csv"}


def write(path, rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


@pytest.fixture
def run(tmp_path, capsys):
    """The exit code of the command, what it prints, and the file of the questions after it."""
    linked = tmp_path / "linked"
    reader = {"reader": "test", "reader_version": "1"}
    document = {"source": "cvm_ipe", "source_id": "P1", "version": 1}
    place = {**document, "page": 3, "quote": "Limite<=3,50", **reader}
    write(tmp_path / "facts/company.jsonl", [{"cnpj": ISSUER, "name": ROW["issuer"], "cd_cvm": 99999}])
    write(linked / "cvm/provider.jsonl", [{"cnpj": None, "name": "AUDITORA EXEMPLO"}])
    write(linked / "cvm/service.jsonl", [{
        "provider_cnpj": None, "provider_name": "AUDITORA EXEMPLO", "asset_code": None, "company_cnpj": ISSUER,
        "role": "auditor", "start_date": "2024-01-01", "end_date": None, "reference_date": None,
        "source_file": "aud.csv", "row_key": "1", **reader}])
    write(linked / "trustee/document.jsonl", [{**document, "doc_type": "Report", "company_cnpj": ISSUER}])
    write(linked / "trustee/page.jsonl", [{**document, "page": 3, "text_sha256": "a" * 64, "text_length": 12}])
    write(linked / "trustee/instrument.jsonl", [{"asset_code": "EXMP11", "issuer_cnpj": ISSUER, **place}])
    write(linked / "trustee/covenant_test.jsonl", [{
        "asset_code": "EXMP11", "company_cnpj": None, "state": "read", "metric": "net_debt_to_ebitda",
        "metric_as_written": "Dívida Líquida/EBITDA", "comparator": "<=", "limit_value": 3.5, "level": 2.0,
        "level_unit": "times", "period_end": "2025-12-31", "result_as_printed": None, "breach_condition": None,
        "index_owner": "issuer", **place}])

    def command(answer, *more, sql=SQL):
        path = linked / "questions.json"
        content = {"note": "invented", "questions": [{"id": "q1", "question": "Qual?", "sql": sql, "answer": answer}]}
        path.write_text(json.dumps(content), encoding="utf-8")
        code = questions.main([str(linked), "--facts", str(tmp_path / "facts"), *more])
        printed = capsys.readouterr()
        return code, printed.out + printed.err, json.loads(path.read_text(encoding="utf-8"))
    return command


def test_the_stored_answer_passes(run):
    code, printed, _ = run([ROW])
    assert code == 0
    assert "ok q1: 1 rows" in printed


@pytest.mark.parametrize("answer", [[ROW | {"limit_value": "3.75"}], [ROW, ROW], []])
def test_another_answer_fails_and_the_file_stays(run, answer):
    code, printed, content = run(answer)
    assert code == 1
    assert "DIFFERENT q1" in printed
    assert content["questions"][0]["answer"] == answer


def test_write_stores_the_answer_and_keeps_the_rest(run):
    code, _, content = run([], "--write")
    assert code == 0
    assert content["questions"][0]["answer"] == [ROW]
    assert content["note"] == "invented" and content["questions"][0]["sql"] == SQL


@pytest.mark.parametrize("sql", [["SELECT 1 AS one WHERE false"], ["SELECT nothing FROM company"]])
def test_an_empty_answer_or_a_failed_query_fails(run, sql):
    for more in ([], ["--write"]):
        code, printed, content = run([], *more, sql=sql)
        assert code == 1
        assert "no answers" in printed
        assert content["questions"][0]["answer"] == []
