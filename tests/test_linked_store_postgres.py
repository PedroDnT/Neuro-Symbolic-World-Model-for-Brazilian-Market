"""The linked store on a real, temporary Postgres 16 server: the same rows, comments and constraints as in DuckDB."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import duckdb
import pytest

from src.linked import postgres
from src.linked.load import SCHEMA, load, prepare

ROOT = Path(__file__).parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "linked"
NAMES = ("cvm", "dfp", "rating", "trustee")
INPUTS = [FIXTURES / name for name in NAMES]
# Quotes, line breaks, the end mark and the null mark of COPY, SQL parameters, and other characters that end a line.
HARD = "d'água \"x\" \\ \\n \\N\n\\.\n\r\n\tfim; -- $1 %s ? \x0b\x0c\x08\x1f\x85\u2028 é \U0001d11e {a,b}"

needs_postgres = pytest.mark.skipif(
    not (postgres.BIN / "postgres").exists(), reason=f"no Postgres 16 binaries in {postgres.BIN}"
)


@pytest.fixture
def temp(tmp_path, monkeypatch):
    """A directory for the servers of 1 test, open to the user that runs Postgres. It must be empty at the end."""
    work = Path(tempfile.mkdtemp(prefix="lp-", dir="/tmp"))  # short, because a socket path has at most 107 bytes
    work.chmod(0o755)
    monkeypatch.setattr(tempfile, "tempdir", str(work))
    monkeypatch.setenv("TMPDIR", str(work))
    yield work
    left = list(work.iterdir())
    shutil.rmtree(work)
    assert left == []


@pytest.fixture
def loaded(temp):
    """The fixtures in DuckDB, and in a Postgres server that a test can change."""
    with duckdb.connect() as con, postgres.server() as psql:
        load(con, INPUTS)
        psql(SCHEMA.read_text(encoding="utf-8"))
        rows, _ = prepare(INPUTS)
        postgres.write(psql, rows)
        yield postgres.duckdb_store(con), psql, rows


def change(facts, table, **changes):
    """Change some fields of the first record of a file."""
    path = facts / f"{table}.jsonl"
    first, *others = path.read_text(encoding="utf-8").split("\n")
    path.write_text("\n".join([json.dumps({**json.loads(first), **changes}), *others]), encoding="utf-8")


@needs_postgres
def test_the_command_finds_the_same_store_and_a_second_load_writes_nothing(temp, capsys):
    assert postgres.main(["--check", str(FIXTURES)]) == 0
    out = capsys.readouterr().out
    assert "covenant_test: 2 rows equal, load 1 wrote 2, load 2 wrote 0\n" in out
    assert "28 rows in 13 tables equal, 0 records refused\n" in out


@needs_postgres
def test_a_value_with_quotes_line_breaks_and_backslashes_is_the_same(temp, tmp_path):
    inputs = [Path(shutil.copytree(facts, tmp_path / facts.name)) for facts in INPUTS]
    change(inputs[3], "covenant_test", quote=HARD, breach_condition="\\N", result_as_printed="\\.")
    with duckdb.connect() as con:
        load(con, inputs)
        found = con.execute("SELECT quote, breach_condition, result_as_printed FROM covenant_test").fetchall()
    assert (HARD, "\\N", "\\.") in found
    assert "covenant_test: 2 rows equal" in postgres.check(inputs)


CHANGES = [
    ("UPDATE covenant_test SET level = level + 0.000001 WHERE level IS NOT NULL", "covenant_test"),
    ("UPDATE debt_line SET swapped_to_cdi = NOT swapped_to_cdi", "debt_line"),
    ("UPDATE document SET received = received + 1", "document"),
    ("UPDATE service SET start_date = NULL, end_date = NULL", "service"),
    ("UPDATE covenant SET quote = quote || ' '", "covenant"),
    ("DELETE FROM audit_opinion", "audit_opinion"),
    ("COMMENT ON COLUMN company.name IS 'other'", "comments"),
    ("ALTER TABLE company RENAME CONSTRAINT uq_company_cd_cvm TO other", "constraints"),
    ("ALTER TABLE company ALTER name DROP NOT NULL", "columns"),
]


@needs_postgres
def test_each_kind_of_difference_is_found(loaded):
    expected, psql, _ = loaded
    assert postgres.differences(expected, postgres.postgres_store(psql)) == []
    parts = set()
    for statement, part in CHANGES:
        psql(statement)
        parts.add(part)
        messages = postgres.differences(expected, postgres.postgres_store(psql))
        assert {message.split(":")[0] for message in messages} == parts


@needs_postgres
def test_an_upsert_writes_only_the_changed_row_and_a_null_erases_no_value(loaded):
    _, psql, rows = loaded
    company = next(row for row in rows["company"] if row["cd_cvm"])
    code, company["cd_cvm"], company["name"] = company["cd_cvm"], None, "Novo Nome"
    assert {table: count for table, count in postgres.write(psql, rows).items() if count} == {"company": 1}
    assert psql("COPY (SELECT cd_cvm FROM company WHERE name = 'Novo Nome') TO STDOUT;") == f"{code}\n"


@needs_postgres
def test_an_error_fails_the_command_and_removes_the_server(temp, monkeypatch, capsys):
    monkeypatch.setattr(postgres, "write", lambda psql, rows: psql("SELECT * FROM no_table"))
    assert postgres.main(["--check", str(FIXTURES)]) == 1
    assert 'relation "no_table" does not exist' in capsys.readouterr().err


@needs_postgres
def test_a_stopped_command_removes_its_server(temp):
    command = [sys.executable, "-m", "src.linked.postgres", "--check", str(FIXTURES)]
    with subprocess.Popen(command, cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL) as process:
        while process.poll() is None and not list(temp.glob("*/.s.PGSQL.5432")):
            time.sleep(0.01)
        pid = int(next(temp.glob("*/.s.PGSQL.5432.lock")).read_text().split("\n")[0])
        process.terminate()
        assert process.wait(60) == 143
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)


@needs_postgres
def test_the_server_has_no_tcp_port_and_ignores_the_environment_of_the_caller(temp, monkeypatch):
    monkeypatch.setenv("PGHOST", "db.invalid")
    monkeypatch.setenv("PGOPTIONS", "-c search_path=other")
    with postgres.server() as psql:
        assert psql("COPY (SELECT current_setting('listen_addresses'), current_schema()) TO STDOUT;") == "\tpublic\n"


def test_without_the_binaries_or_the_input_the_command_fails(tmp_path, monkeypatch, capsys):
    assert postgres.main(["--check", str(tmp_path / "none")]) == 1
    assert "is not a directory" in capsys.readouterr().err
    monkeypatch.setattr(postgres, "BIN", tmp_path)
    assert postgres.main(["--check", str(FIXTURES)]) == 1
    assert f"no Postgres 16 in {tmp_path}" in capsys.readouterr().err
