"""Draw the companies of the test on new companies, before any of their notes is opened.

Frame: the ranked filers of src/pages/universe.py (DFP 2025, not financial, 1 for each economic group) with a filed
debt of R$ 100 million or more. Left out: the 25 companies of store/universe_round1.csv and those of
store/obligations/filings.csv, because the instructions and the checks were written with their notes in view.
The frame is cut into 3 groups of equal size by debt. Each group is put in a random order with a fixed seed.
The first 10 of each group are the sample. The next ones are the reserves, in their order.

Output: store/obligations_new/sample.csv
Run:    python -m src.obligations.sample
"""
from __future__ import annotations

import csv
import random
from pathlib import Path

from src.data_ingestion.download import CVM_BASE
from src.pages.cache import UNIVERSE_CSV, cache_dir, fetch
from src.pages.universe import YEAR, rank_filers

ROOT = Path(__file__).resolve().parents[2] / "store"
SEED, GROUPS, SIZE, MINIMUM = 20261227, 3, 10, 100_000_000


def draw(rows: list[dict], seen: set[int]) -> list[dict]:
    """rows: the filers with cd_cvm and debt_brl. The result holds every filer of the frame, in the order of the draw."""
    frame = sorted((row for row in rows if row["cd_cvm"] not in seen and row["debt_brl"] >= MINIMUM),
                   key=lambda row: (-row["debt_brl"], row["cd_cvm"]))
    generator, drawn = random.Random(SEED), []
    for group in range(GROUPS):
        members = frame[len(frame) * group // GROUPS:len(frame) * (group + 1) // GROUPS]
        generator.shuffle(members)
        drawn += [{"group": group + 1, "order": order, **row} for order, row in enumerate(members, start=1)]
    return drawn


def codes(path: Path) -> set[int]:
    with open(path, encoding="utf-8", newline="") as handle:
        return {int(row["cd_cvm"]) for row in csv.DictReader(handle)}


def main() -> None:
    name = f"dfp_cia_aberta_{YEAR}.zip"
    ranked = rank_filers(fetch(f"{CVM_BASE}/DOC/DFP/DADOS/{name}", cache_dir() / name),
                         fetch(f"{CVM_BASE}/CAD/DADOS/cad_cia_aberta.csv", cache_dir() / "cad_cia_aberta.csv"))
    rows = [{"cd_cvm": int(row.cd_cvm), "name": row.DENOM_CIA, "sector": row.sector, "debt_brl": round(row.debt_brl),
             "reference_date": row.DT_REFER, "id_doc": int(row.ID_DOC), "version": int(row.version), "received": row.DT_RECEB}
            for row in ranked[ranked["excluded"] == ""].itertuples()]
    drawn = draw(rows, codes(UNIVERSE_CSV) | codes(ROOT / "obligations" / "filings.csv"))
    out = ROOT / "obligations_new" / "sample.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, list(drawn[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(drawn)
    print(f"{len(drawn)} companies in the frame, {GROUPS * SIZE} in the sample")


if __name__ == "__main__":
    main()
