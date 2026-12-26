"""Relative maturity periods: the month arithmetic of periods.py and the check of the loader."""
import calendar
from datetime import date, timedelta

import duckdb
import pytest

from src.warehouse.build import build
from src.warehouse.load import LoadError, load
from src.warehouse.periods import calendar_years
from tests.test_warehouse_load import FIXTURES, add, check_drop, clean, facts, query, read, write  # noqa: F401

DECEMBER, MARCH = date(2025, 12, 31), date(2025, 3, 31)
# A bucket of the company that closes in December (reference date 2024-12-31), as a change to its first bucket.
RELATIVE = {
    "period_label": "De 1 a 2 anos", "period_basis": "relative", "from_months": 12, "to_months": 24,
    "first_year": 2026, "last_year": 2026,
}


@pytest.mark.parametrize(
    "reference, from_months, to_months, years",
    [
        (DECEMBER, 0, 12, (2026, 2026)),
        (DECEMBER, 12, 24, (2027, 2027)),
        (DECEMBER, 24, 60, (2028, 2030)),
        (DECEMBER, 60, None, (2031, None)),
        (DECEMBER, 0, 6, (2026, 2026)),
        (DECEMBER, 6, 12, (2026, 2026)),
        # The year closes on 31 March: 1 April 2025 to 31 March 2026, and so on.
        (MARCH, 0, 12, (2025, 2026)),
        (MARCH, 12, 24, (2026, 2027)),
        (MARCH, 24, 60, (2027, 2030)),
        (MARCH, 60, None, (2030, None)),
        (MARCH, 0, 9, (2025, 2025)),  # up to 31 December 2025
        (MARCH, 9, 12, (2026, 2026)),  # from 1 January 2026
        # A month end stays a month end: 30 June + 6 months is 31 December, not 30 December.
        (date(2025, 6, 30), 6, 12, (2026, 2026)),
        (date(2025, 2, 28), 10, 22, (2026, 2026)),
        (date(2024, 2, 29), 10, 22, (2025, 2025)),
        # Not a month end: 30 December + 12 months is 30 December, so 1 day of the old year is left.
        (date(2025, 12, 30), 12, 24, (2026, 2027)),
        (date(2024, 2, 28), 10, 22, (2024, 2025)),
        (date(9999, 12, 31), 12, 24, (10001, 10001)),  # no crash on an absurd date
    ],
)
def test_the_years_of_a_period(reference, from_months, to_months, years):
    assert calendar_years(reference, from_months, to_months) == years


def add_months(day, months):
    """The date itself, as an independent check: a month end goes to a month end, else the day is cut to fit."""
    year, month = divmod(day.year * 12 + day.month - 1 + months, 12)
    last = calendar.monthrange(year, month + 1)[1]
    at_end = (day + timedelta(days=1)).day == 1
    return date(year, month + 1, last if at_end else min(day.day, last))


def test_the_years_are_those_of_the_first_and_the_last_day():
    for offset in range(4 * 366):  # every day of 2023 to 2026, so also 29 February 2024
        reference = date(2023, 1, 1) + timedelta(days=offset)
        for from_months, to_months in [(0, 1), (0, 12), (5, 6), (6, 12), (11, 13), (12, 24), (24, 60)]:
            first = add_months(reference, from_months) + timedelta(days=1)
            last = add_months(reference, to_months)
            assert calendar_years(reference, from_months, to_months) == (first.year, last.year), reference


@pytest.mark.parametrize("from_months, to_months", [(-1, 12), (12, 12), (24, 12), (0, 0)])
def test_a_period_that_is_no_period_is_refused(from_months, to_months):
    with pytest.raises(ValueError):
        calendar_years(DECEMBER, from_months, to_months)


def test_a_relative_schedule_of_a_march_year_is_stored_with_label_months_and_years(tmp_path):
    build(FIXTURES, tmp_path / "wh.duckdb")
    rows = query(
        tmp_path / "wh.duckdb",
        "SELECT period_label, from_months, to_months, first_year, last_year FROM maturity_bucket "
        "JOIN document USING (id_doc) WHERE period_basis = 'relative' AND reference_date = '2025-03-31' "
        "ORDER BY from_months",
    )
    assert rows == [
        ("Até 1 ano", 0, 12, 2025, 2026),
        ("De 1 a 2 anos", 12, 24, 2026, 2027),
        ("De 2 a 5 anos", 24, 60, 2027, 2030),
        ("Acima de 5 anos", 60, None, 2030, None),
    ]


def test_a_relative_period_of_a_december_year_loads(tmp_path, facts):
    add(facts, "maturity_bucket", **RELATIVE)
    add(facts, "maturity_bucket", **{**RELATIVE, "from_months": 60, "to_months": None, "first_year": 2030, "last_year": None})
    assert build(facts, tmp_path / "wh.duckdb").drops == []


def test_the_label_circulante_can_be_a_calendar_year_or_months(tmp_path, facts):
    """The label prints no year; the 2 forms give the same years for a company that closes in December."""
    calendar_year = {**RELATIVE, "period_label": "Circulante", "period_basis": "calendar", "from_months": None,
                     "to_months": None, "first_year": 2025, "last_year": 2025}
    add(facts, "maturity_bucket", **calendar_year)
    add(facts, "maturity_bucket", **{**calendar_year, "period_basis": "relative", "from_months": 0, "to_months": 12})
    assert build(facts, tmp_path / "wh.duckdb").drops == []
    rows = query(
        tmp_path / "wh.duckdb",
        "SELECT period_basis, first_year, last_year FROM maturity_bucket WHERE period_label = 'Circulante' ORDER BY 1",
    )
    assert rows == [("calendar", 2025, 2025), ("relative", 2025, 2025)]


def test_a_calendar_period_has_no_months(tmp_path):
    build(FIXTURES, tmp_path / "wh.duckdb")
    rows = query(
        tmp_path / "wh.duckdb",
        "SELECT DISTINCT from_months, to_months FROM maturity_bucket WHERE period_basis = 'calendar'",
    )
    assert rows == [(None, None)]


@pytest.mark.parametrize(
    "changes, reason",
    [
        ({"first_year": 2025}, "years_mismatch"),
        ({"last_year": 2027}, "years_mismatch"),
        ({"last_year": None}, "years_mismatch"),
        ({"to_months": None}, "years_mismatch"),
        ({"from_months": None}, "months_missing"),
        ({"to_months": 12}, "months_reversed"),
        ({"from_months": -1}, "from_months: greater_than_equal"),
        ({"from_months": 12.5}, "from_months: int_type"),
        ({"from_months": ...}, "from_months: missing"),
        ({"to_months": ...}, "to_months: missing"),
        ({"period_basis": ...}, "period_basis: missing"),
        ({"period_basis": "fiscal"}, "period_basis: literal_error"),
        ({"period_basis": "calendar"}, "months_on_calendar_period"),
        ({"period_basis": "calendar", "from_months": None}, "months_on_calendar_period"),
    ],
)
def test_a_bad_period_is_dropped_and_counted_and_the_rest_is_unchanged(clean, facts, changes, reason):
    check_drop(clean, facts, "maturity_bucket", reason, {**RELATIVE, **changes})


def test_the_drop_shows_the_years_that_follow_from_the_reference_date(tmp_path, facts):
    add(facts, "maturity_bucket", **{**RELATIVE, "first_year": 2025})
    report = build(facts, tmp_path / "wh.duckdb")
    detail = "years_mismatch (2025 to 2026 written, 2026 to 2026 from reference_date 2024-12-31)"
    assert [drop.detail for drop in report.drops] == [detail]


def test_a_relative_period_without_a_reference_date_is_dropped_with_its_own_reason(tmp_path, facts):
    documents = read(facts, "document")
    write(facts, "document", [{**document, "reference_date": None} for document in documents])
    report = build(facts, tmp_path / "wh.duckdb")
    # The 4 buckets of the relative schedule go; the calendar ones need no reference date.
    assert report.dropped("maturity_bucket") == {"no_reference_date": 4}
    assert len(report.drops) == 4
    assert query(tmp_path / "wh.duckdb", "SELECT DISTINCT period_basis FROM maturity_bucket") == [("calendar",)]


def test_an_orphan_with_wrong_years_fails_the_load_and_is_not_a_drop(tmp_path, facts):
    add(facts, "maturity_bucket", **{**RELATIVE, "first_year": 2025, "id_doc": 8888})
    with pytest.raises(LoadError, match="document id_doc=8888 is not in the store"):
        build(facts, tmp_path / "wh.duckdb")


@pytest.mark.parametrize(
    "change",
    ["from_months = NULL", "period_basis = 'calendar'", "to_months = 0", "period_basis = 'calendar', from_months = NULL"],
)
def test_the_table_itself_refuses_inconsistent_months(change):
    with duckdb.connect() as con:
        load(con, FIXTURES)
        with pytest.raises(duckdb.ConstraintException, match="CHECK"):
            con.execute(f"UPDATE maturity_bucket SET {change} WHERE to_months = 12")
