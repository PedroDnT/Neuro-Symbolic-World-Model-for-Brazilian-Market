"""Compute all scores again from the run directories and the gold, and compare them with the saved files.

    python -m src.benchmark.check_winner store/benchmark

It fails when winner.json or a scores.json is missing, is another one, or should not be there.

Exit code: 0 the same, 1 any difference, 2 wrong arguments.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Optional

from src.benchmark.score import SCORES, WINNER, Benchmark, as_text


def differences(directory: Path) -> tuple[list[str], dict]:
    """(problems, winner.json as it must be)."""
    fresh = Benchmark(directory).build()
    saved = {str(path.relative_to(directory)): path for path in [directory / WINNER, *directory.glob(f"*/{SCORES}")]
             if path.is_file()}
    problems = [f"{name}: no such file" for name in sorted(fresh.keys() - saved.keys())]
    problems += [f"{name}: this configuration has no result" for name in sorted(saved.keys() - fresh.keys())]
    problems += [f"{name}: not what the runs and the gold give" for name in sorted(fresh.keys() & saved.keys())
                 if saved[name].read_bytes() != as_text(fresh[name]).encode()]
    return problems, fresh[WINNER]


def main(arguments: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m src.benchmark.check_winner", description=__doc__.split("\n")[0])
    parser.add_argument("directory", type=Path, help="the directory store/benchmark, beside gold/")
    given = parser.parse_args(arguments)
    try:
        problems, winner = differences(given.directory)
    except (OSError, ValueError, KeyError) as error:
        problems, winner = [f"cannot compute the scores: {type(error).__name__}: {error}"], {}
    for problem in problems:
        print(f"error: {problem}", file=sys.stderr)
    if problems:
        return 1
    print(f"ok: winner {winner['winner']}: {winner['reason']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
