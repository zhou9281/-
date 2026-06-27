"""
Date calculation helpers for semester-based scheduling.
All date math is pure Python stdlib — no external dependencies.
"""
from datetime import date, timedelta


def week_start_date(semester_start: date, week_number: int) -> date:
    """Return the Monday of the given week_number relative to semester_start.

    semester_start may be any weekday; week 1 always starts on that day.
    Week numbers are 1-indexed.
    """
    return semester_start + timedelta(weeks=week_number - 1)


def week_end_date(semester_start: date, week_number: int) -> date:
    """Return the Sunday after the given week's Monday."""
    monday = week_start_date(semester_start, week_number)
    return monday + timedelta(days=6)


def session_date(semester_start: date, week_number: int, day_of_week: int) -> date:
    """Calculate the exact date for a session on a given week and day.

    Args:
        semester_start: the first day of the semester (any weekday).
        week_number: 1-indexed week within the semester.
        day_of_week: 0=Monday … 6=Sunday (Python weekday() convention).

    Returns the date of that session.
    """
    monday = week_start_date(semester_start, week_number)
    return monday + timedelta(days=day_of_week)


def semester_end_date(semester_start: date, total_weeks: int) -> date:
    """Return the last day (Sunday) of the semester's final week."""
    last_monday = week_start_date(semester_start, total_weeks)
    return last_monday + timedelta(days=6)


def expand_weeks(weeks_str: str) -> list[int]:
    """Parse a weeks string into a sorted list of week numbers.

    Supports two formats:
        "1-16" → [1, 2, 3, ..., 16]
        "1,3,5,7,9,11,13,15" → [1, 3, 5, 7, 9, 11, 13, 15]
    """
    if "-" in weeks_str and "," not in weeks_str:
        parts = weeks_str.split("-")
        if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
            return list(range(int(parts[0]), int(parts[1]) + 1))
    return [int(w.strip()) for w in weeks_str.split(",") if w.strip().isdigit()]


def dates_in_range(
    semester_start: date,
    weeks_str: str,
    day_of_week: int,
    query_start: date,
    query_end: date,
) -> list[tuple[int, date]]:
    """Return (week_number, date) pairs for this session falling in [query_start, query_end].

    Useful for the buffer display: query a date range and find which weeks are visible.
    """
    result = []
    for week in expand_weeks(weeks_str):
        d = session_date(semester_start, week, day_of_week)
        if query_start <= d <= query_end:
            result.append((week, d))
    return result
