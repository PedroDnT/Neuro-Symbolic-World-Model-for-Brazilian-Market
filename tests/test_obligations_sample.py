from __future__ import annotations

import csv

from src.obligations import sample


def rows(name):
    with open(sample.ROOT / "obligations_new" / name, encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def test_the_stored_sample_is_the_draw_of_the_seed():
    stored = [{**row, **{name: int(row[name]) for name in ("group", "order", "cd_cvm", "debt_brl")}} for row in rows("sample.csv")]
    filers = [{name: value for name, value in row.items() if name not in ("group", "order")} for row in stored]
    assert sample.draw(filers[::-1], set()) == stored


def test_no_company_of_the_sample_was_in_view():
    seen = sample.codes(sample.UNIVERSE_CSV) | sample.codes(sample.ROOT / "obligations" / "filings.csv")
    assert not seen & sample.codes(sample.ROOT / "obligations_new" / "sample.csv")


def test_seen_and_small_companies_are_not_drawn():
    filers = [{"cd_cvm": code, "debt_brl": debt} for code, debt in ((1, 10**9), (2, 10**9), (3, 10**7), (4, 10**10), (5, 10**8))]
    assert {row["cd_cvm"] for row in sample.draw(filers, {2})} == {1, 4, 5}
