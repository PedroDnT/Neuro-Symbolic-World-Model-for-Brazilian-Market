"""How sure are the numbers of a run? 95 % intervals from random draws of the companies.

    python -m src.obligations.interval --store DIR --out DIR

Each draw takes as many companies as the key has, with replacement (10,000 draws, seed 20261227). It writes
OUT/interval.json. A fact is counted as in src/obligations/run.py, and the facts that all models give are 1 more reader.
"""
from __future__ import annotations

import argparse
import random
from pathlib import Path
from typing import Any

from src.extraction_v2.writer import read_json, write_json
from src.obligations.gold import filings, read_pages
from src.obligations.run import key_of, pair, settle_run

SEED, DRAWS = 20261227, 10_000


def _rates(counts: list[tuple[int, int, int, int]]) -> tuple[float, float, float]:
    right, wrong, covered, missing = (sum(column) for column in zip(*counts))
    precision = right / (right + wrong) if right + wrong else 1.0
    recall = covered / (covered + missing) if covered + missing else 1.0
    return precision, recall, 2 * precision * recall / (precision + recall) if precision + recall else 0.0


def interval(counts: list[tuple[int, int, int, int]], draws: int = DRAWS) -> dict[str, list[float]]:
    """counts: (right, wrong, covered, missing) of each company. Gives [value, low, high] for each rate."""
    generator, found = random.Random(SEED), []
    for _ in range(draws):
        found.append(_rates(generator.choices(counts, k=len(counts))))
    result = {}
    for name, value, column in zip(("precision", "recall", "f1"), _rates(counts), zip(*found)):
        ordered = sorted(column)
        result[name] = [round(one, 3) for one in (value, ordered[int(draws * 0.025)], ordered[int(draws * 0.975) - 1])]
    return result


def intervals(out: Path, store: Path) -> dict[str, Any]:
    asides, counts = read_json(store / "set_aside.json"), {}
    models = sorted(path for path in out.iterdir() if path.is_dir())
    for filing in filings(store).values():
        pages, given = read_pages(filing, store / "pages"), {}
        for model in models:
            path = model / f"{filing.id_doc}.json"
            given[model.name] = settle_run(read_json(path), pages, filing)[1] if path.exists() else set()
        given["all models"] = set.intersection(*given.values())
        _, gold, instead = key_of(store, filing.id_doc)
        aside = [tuple(fact) for fact in asides.get(str(filing.id_doc), [])]
        for name, facts in given.items():
            for part, lease in (("facts", False), ("lease_maturities", True)):
                one = pair({fact for fact in gold if (fact[0] == "lease_maturity") is lease},
                           {fact for fact in facts if (fact[0] == "lease_maturity") is lease}, instead, aside)
                counts.setdefault(name, {}).setdefault(part, []).append(
                    tuple(len(one[kind]) for kind in ("right", "wrong", "covered", "missing")))
    return {name: {part: interval(value) for part, value in parts.items()} for name, parts in counts.items()}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--store", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    options = parser.parse_args()
    table = intervals(options.out, options.store)
    write_json(options.out / "interval.json", table)
    for reader, rows in table.items():
        print(reader, rows)
