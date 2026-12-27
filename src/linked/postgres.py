"""Prove that the linked store is the same in Postgres: python -m src.linked.postgres --check DIR...

Each DIR is an input directory of src/linked/build.py, or holds such directories. The command starts a temporary
Postgres 16 server that has only a unix socket in a private directory, runs schema.sql as it is, and loads the rows
twice with the upsert of load.py. After each load it compares the rows, columns, comments and constraints with the
DuckDB store of the same input. The exit code is 0 only when all is equal and the second load wrote no row. The server
and its directory are always removed.

There is no Postgres driver here, so psql carries the rows: COPY puts them in a temporary table and the upsert reads
them from there. No value is ever part of an SQL text.
"""
from __future__ import annotations

import argparse
import os
import pwd
import re
import signal
import subprocess
import sys
import tempfile
import time
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path
from typing import Any, Callable, Iterable, Iterator

import duckdb

from src.linked.load import SCHEMA, load, prepare, upsert_sql
from src.linked.records import CONTRACTS
from src.warehouse.load import LoadError

BIN = Path("/usr/lib/postgresql/16/bin")
SERVER_USER = "postgres"  # Postgres refuses to run as root, so root starts it as this system user
START_SECONDS = 60
# The text format of COPY. It has no line break inside a value, so no value can look like the end of the data.
ESCAPES = str.maketrans({
    "\\": r"\\", "\b": r"\b", "\f": r"\f", "\n": r"\n", "\r": r"\r", "\t": r"\t", "\v": r"\v"
})

Psql = Callable[[str], str]
Rows = dict[str, list[dict[str, Any]]]
Store = dict[str, list[str]]  # table name, or "columns", "comments", "constraints" -> sorted lines of COPY text

# The same 3 questions to the 2 catalogs.
POSTGRES_CATALOG = {
    "columns": """
        SELECT relname, attnum, attname, format_type(atttypid, atttypmod), attnotnull
        FROM pg_attribute JOIN pg_class ON pg_class.oid = attrelid
        WHERE relkind = 'r' AND relnamespace = 'public'::regnamespace AND attnum > 0 AND NOT attisdropped""",
    "comments": """
        SELECT relname, attname, description
        FROM pg_description
        JOIN pg_class ON pg_class.oid = objoid AND classoid = 'pg_class'::regclass
        LEFT JOIN pg_attribute ON attrelid = objoid AND attnum = objsubid AND objsubid > 0
        WHERE relnamespace = 'public'::regnamespace""",
    "constraints": """
        SELECT child.relname, CASE contype WHEN 'u' THEN 'UNIQUE' ELSE 'FOREIGN KEY' END,
            (SELECT string_agg(attname, ', ' ORDER BY place) FROM unnest(conkey) WITH ORDINALITY AS k (num, place)
             JOIN pg_attribute ON attrelid = conrelid AND attnum = num),
            parent.relname,
            (SELECT string_agg(attname, ', ' ORDER BY place) FROM unnest(confkey) WITH ORDINALITY AS k (num, place)
             JOIN pg_attribute ON attrelid = confrelid AND attnum = num),
            conname
        FROM pg_constraint
        JOIN pg_class child ON child.oid = conrelid
        LEFT JOIN pg_class parent ON parent.oid = confrelid
        WHERE connamespace = 'public'::regnamespace AND contype IN ('u', 'f')""",
}
DUCKDB_CATALOG = {
    "columns": """
        SELECT table_name, column_index, column_name,
            replace(replace(lower(data_type), 'varchar', 'text'), 'decimal', 'numeric'), NOT is_nullable
        FROM duckdb_columns() WHERE NOT internal""",
    "comments": """
        SELECT table_name, NULL, comment FROM duckdb_tables() WHERE comment IS NOT NULL
        UNION ALL
        SELECT table_name, column_name, comment FROM duckdb_columns() WHERE NOT internal AND comment IS NOT NULL""",
    "constraints": """
        SELECT table_name, constraint_type, array_to_string(constraint_column_names, ', '), referenced_table,
            nullif(array_to_string(referenced_column_names, ', '), '')
        FROM duckdb_constraints() WHERE constraint_type IN ('UNIQUE', 'FOREIGN KEY')""",
}


class PostgresError(Exception):
    """The server or a statement failed."""


def _run(command: list[Any], **options: Any) -> str:
    done = subprocess.run(list(map(str, command)), capture_output=True, **options)
    if done.returncode:
        raise PostgresError(f"{Path(command[0]).name} failed:\n{done.stderr.decode(errors='replace').strip()}")
    return done.stdout.decode()


@contextmanager
def server() -> Iterator[Psql]:
    """A new empty server. It gives a function that runs an SQL script in 1 transaction and returns the output."""
    if missing := [name for name in ("initdb", "postgres", "pg_isready", "psql") if not (BIN / name).exists()]:
        raise PostgresError(f"no Postgres 16 in {BIN}: {', '.join(missing)} not found")
    with tempfile.TemporaryDirectory(prefix="linked-pg-") as work:
        # A clean environment, so that no PGHOST or PGSERVICE of the caller can lead to another server.
        options: dict[str, Any] = {"cwd": work, "env": {"PATH": os.defpath, "LC_ALL": "C", "PGCLIENTENCODING": "UTF8"}}
        if os.geteuid() == 0:
            try:
                user = pwd.getpwnam(SERVER_USER)
            except KeyError as error:
                raise PostgresError(f"root needs the system user {SERVER_USER} to start the server") from error
            os.chown(work, user.pw_uid, user.pw_gid)
            options |= {"user": user.pw_uid, "group": user.pw_gid, "extra_groups": []}
        data, log = Path(work) / "data", Path(work) / "log"
        # The directory is open to 1 system user only, so the socket needs no password.
        _run([BIN / "initdb", "-D", data, "-U", "postgres", "-A", "trust", "-E", "UTF8", "--no-sync"], **options)
        address = ["-h", work, "-U", "postgres", "-d", "postgres"]
        with log.open("wb") as out:
            process = subprocess.Popen(
                [str(BIN / "postgres"), "-D", str(data), "-k", work, "-c", "listen_addresses=", "-F"],
                stdin=subprocess.DEVNULL, stdout=out, stderr=out, **options,
            )
        try:
            _wait(process, [str(BIN / "pg_isready"), "-q", *address], log, options)
            command = [BIN / "psql", "-X", "-1", "-v", "ON_ERROR_STOP=1", *address, "-f", "-"]
            yield lambda script: _run(command, input=script.encode(), **options)
        finally:
            process.send_signal(signal.SIGINT)  # a fast shutdown: it does not wait for clients
            try:
                process.wait(START_SECONDS)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


def _wait(process: subprocess.Popen, ready: list[str], log: Path, options: dict[str, Any]) -> None:
    end = time.monotonic() + START_SECONDS
    while subprocess.run(ready, **options).returncode:
        if process.poll() is not None or time.monotonic() > end:
            raise PostgresError(f"the server did not start:\n{log.read_text(errors='replace').strip()}")
        time.sleep(0.05)


def _line(values: Iterable[Any]) -> str:
    """1 row in the text format of COPY, as Postgres itself writes it."""

    def text(value: Any) -> str:
        if value is None:
            return r"\N"
        if isinstance(value, bool):
            return "t" if value else "f"
        return format(value, "f") if isinstance(value, Decimal) else str(value).translate(ESCAPES)

    return "\t".join(map(text, values))


def write(psql: Psql, rows: Rows) -> dict[str, int]:
    """Upsert the rows of load.prepare in 1 transaction. It returns the rows that Postgres wrote, for each table."""
    script = []
    filled = [table for table, records in rows.items() if records]
    for table in filled:
        columns = list(rows[table][0])
        names = ", ".join(columns)
        # The upsert of load.py, with the rows of a table in the place of its VALUES.
        insert, conflict = upsert_sql(table, columns, 0).split(" VALUES ")
        script += [
            f"CREATE TEMP TABLE incoming (LIKE {table});",
            f"COPY incoming ({names}) FROM STDIN;",
            *(_line(row[column] for column in columns) for row in rows[table]),
            "\\.",
            f"{insert} SELECT {names} FROM incoming {conflict};",
            "DROP TABLE incoming;",
        ]
    counts = re.findall(r"^INSERT 0 (\d+)$", psql("\n".join(script) + "\n"), re.M)
    return dict.fromkeys(rows, 0) | dict(zip(filled, map(int, counts), strict=True))


def postgres_store(psql: Psql) -> Store:
    queries = POSTGRES_CATALOG | {table: f"SELECT * FROM {table}" for table in CONTRACTS}
    # Not splitlines: a text can hold another Unicode line separator, which COPY does not escape.
    return {name: sorted(psql(f"COPY ({query}) TO STDOUT;").split("\n")[:-1]) for name, query in queries.items()}


def _constraint_names() -> dict[tuple[str, str, str], str]:
    """(table, kind, columns) -> name, from the text of schema.sql, because DuckDB does not keep the names."""
    names = {}
    for part in SCHEMA.read_text(encoding="utf-8").split("CREATE TABLE IF NOT EXISTS ")[1:]:
        table = part.split(" ", 1)[0]
        for name, kind, columns in re.findall(r"CONSTRAINT (\w+)\s+(UNIQUE|FOREIGN KEY) \((.*?)\)", part):
            names[table, kind, columns] = name
    return names


def duckdb_store(con: duckdb.DuckDBPyConnection) -> Store:
    queries = DUCKDB_CATALOG | {table: f"SELECT * FROM {table}" for table in CONTRACTS}
    found = {name: con.execute(query).fetchall() for name, query in queries.items()}
    names = _constraint_names()
    found["constraints"] = [(*row, names.get(row[:3], "no name in schema.sql")) for row in found["constraints"]]
    return {name: sorted(map(_line, rows)) for name, rows in found.items()}


def differences(expected: Store, found: Store) -> list[str]:
    """1 message for each part that is not equal, with the first line that only 1 of the 2 stores has."""
    messages = []
    for name, lines in expected.items():
        if lines != found[name]:
            other = found[name]
            messages.append(
                f"{name}: {len(lines)} in DuckDB, {len(other)} in Postgres\n"
                f"  only in DuckDB: {min(set(lines) - set(other), default='none')}\n"
                f"  only in Postgres: {min(set(other) - set(lines), default='none')}"
            )
    return messages


def check(inputs: list[Path]) -> str:
    """Compare the 2 stores of the input directories. It returns the counts, or raises PostgresError."""
    with duckdb.connect() as con:
        report = load(con, inputs)
        expected = duckdb_store(con)
    rows, _ = prepare(inputs)
    with server() as psql:
        psql(SCHEMA.read_text(encoding="utf-8"))
        first = write(psql, rows)
        errors = [f"after load 1: {message}" for message in differences(expected, postgres_store(psql))]
        second = write(psql, rows)
        errors += [f"after load 2: {message}" for message in differences(expected, postgres_store(psql))]
    errors += [f"load 2 wrote {count} rows of {table}" for table, count in second.items() if count]
    if errors:
        raise PostgresError("\n".join(errors))
    lines = [
        f"{table}: {len(expected[table])} rows equal, load 1 wrote {first[table]}, load 2 wrote {second[table]}"
        for table in rows
    ]
    lines.append(", ".join(f"{len(expected[name])} {name} equal" for name in DUCKDB_CATALOG))
    lines.append(f"{sum(first.values())} rows in {len(rows)} tables equal, {len(report.refusals)} records refused")
    return "\n".join(lines)


def _inputs(paths: list[Path]) -> list[Path]:
    """A directory with no JSONL file stands for the directories in it."""
    found = []
    for path in paths:
        inside = sorted(child for child in path.glob("*") if child.is_dir())
        found += inside if inside and not any(path.glob("*.jsonl")) else [path]
    return found


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Compare the linked store in Postgres 16 and in DuckDB.")
    parser.add_argument("--check", type=Path, nargs="+", required=True, metavar="DIR", help="input directories")
    args = parser.parse_args(argv)
    try:
        print(check(_inputs(args.check)))
    except (LoadError, PostgresError) as error:
        print(f"check failed:\n{error}", file=sys.stderr)
        return 1
    print("Postgres and DuckDB hold the same store")
    return 0


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))  # so that a stopped command also removes its server
    sys.exit(main())
