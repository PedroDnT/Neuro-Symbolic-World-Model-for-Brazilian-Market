"""Build store/final again and compare every byte.

    python -m src.evalset.check_rebuild store/final

1. The warehouse is built from the facts of this directory with the command of src.warehouse.build. The file must have
   the same bytes as warehouse.duckdb.
2. Every other file must be what src.evalset.final builds now from the benchmark directory that README.md names,
   which is beside this one.

Exit code: 0 the same, 1 any difference, 2 wrong arguments.
"""
from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path
from typing import Optional

from src.evalset.final import FACTS, README, WAREHOUSE, Refused, files, make, source
from src.warehouse import build as warehouse


def check(directory: Path) -> list[str]:
    problems = []
    with tempfile.TemporaryDirectory() as work:
        rebuilt, fresh = Path(work) / WAREHOUSE, Path(work) / "final"
        if warehouse.main(["--facts", str(directory / FACTS), "--out", str(rebuilt), "--check"]):
            problems.append(f"the warehouse cannot be built from {directory / FACTS}")
        elif not (directory / WAREHOUSE).is_file():
            problems.append(f"{WAREHOUSE}: no such file")
        elif rebuilt.read_bytes() != (directory / WAREHOUSE).read_bytes():
            problems.append(f"{WAREHOUSE}: not the bytes that {FACTS}/ gives")
        if not (directory / README).is_file():
            return [*problems, f"{README}: no such file, and it names the benchmark directory"]
        fresh.mkdir()
        make(directory.resolve().parent / source((directory / README).read_text(encoding="utf-8")), fresh)
        saved, now = files(directory), files(fresh)
        problems += [f"{name}: no such file" for name in sorted(now.keys() - saved.keys() - {WAREHOUSE})]
        problems += [f"{name}: should not be there" for name in sorted(saved.keys() - now.keys())]
        problems += [f"{name}: not what src.evalset.final builds" for name in sorted(now.keys() & saved.keys())
                     if name != WAREHOUSE and saved[name].read_bytes() != now[name].read_bytes()]
    return problems


def main(arguments: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m src.evalset.check_rebuild", description=__doc__.split("\n")[0])
    parser.add_argument("directory", type=Path, help="the directory store/final, beside the directory of its round")
    given = parser.parse_args(arguments)
    try:
        problems = check(given.directory)
    except (Refused, OSError, ValueError, KeyError) as error:
        problems = [f"cannot build again: {type(error).__name__}: {error}"]
    for problem in problems:
        print(f"error: {problem}", file=sys.stderr)
    if not problems:
        print(f"ok: {given.directory} is what its facts and the benchmark give, byte for byte")
    return int(bool(problems))


if __name__ == "__main__":
    sys.exit(main())
