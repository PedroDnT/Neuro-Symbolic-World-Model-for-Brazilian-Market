"""Calendar years of a relative maturity period such as "de 1 a 2 anos".

The loader checks the years of a record with this function, and the extraction fills them with it, so that no
model ever computes a date.
"""
from __future__ import annotations

import calendar
from datetime import date
from typing import Optional

DECEMBER = 11  # months count from 0 here


def calendar_years(reference_date: date, from_months: int, to_months: Optional[int]) -> tuple[int, Optional[int]]:
    """The years of the first and the last day of a period that is given in months from the reference date.

    The period covers the days after reference_date + from_months, up to and including reference_date + to_months.
    No to_months means that the period has no end, and then the last year is None.

    A reference date that is the last day of its month stays one: 30 June + 6 months is 31 December. Any other
    day keeps its number, cut to the length of the month.
    """
    if from_months < 0 or (to_months is not None and to_months <= from_months):
        raise ValueError(f"no period from {from_months} to {to_months} months")
    at_month_end = reference_date.day == calendar.monthrange(reference_date.year, reference_date.month)[1]

    def moved(months: int) -> tuple[int, int]:
        return divmod(reference_date.year * 12 + reference_date.month - 1 + months, 12)

    # Only the year counts, and the first day is in the next year only when the day before it is 31 December.
    year, month = moved(from_months)
    first_year = year + 1 if month == DECEMBER and at_month_end else year
    return first_year, None if to_months is None else moved(to_months)[0]
