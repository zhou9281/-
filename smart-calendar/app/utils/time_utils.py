"""
Time resolution helpers — period schedule lookup, clock-time conversion, date math.
"""
from datetime import date, time, timedelta


def resolve_time_from_periods(period_start: int, period_end: int, period_schedule: dict) -> tuple[str, str]:
    """Resolve a period range to clock times using the semester's period_schedule.

    Returns (start_time_str, end_time_str) like ("08:00", "09:40").
    Uses first period's start and last period's end.
    """
    first_key = str(period_start)
    last_key = str(period_end)
    start = period_schedule.get(first_key, ["08:00", "08:50"])[0]
    end = period_schedule.get(last_key, ["08:50", "09:40"])[1]
    return start, end


def resolve_task_time(task, period_schedule: dict) -> tuple[str | None, str | None]:
    """Resolve a task's actual clock time.

    Priority: task.start_time/end_time > period_schedule derived from task.period_start/end.
    Returns (start_str, end_str) or (None, None).
    """
    # Form B: explicit clock times
    if task.start_time and task.end_time:
        return task.start_time.strftime("%H:%M"), task.end_time.strftime("%H:%M")

    # Form A: period-based
    if task.period_start and task.period_end and period_schedule:
        return resolve_time_from_periods(task.period_start, task.period_end, period_schedule)

    return None, None


def compute_week_and_day(scheduled_date: date, semester_start: date) -> tuple[int, int]:
    """From a concrete date, compute which week (1-indexed) and day_of_week (1=Mon).

    Returns (week_number, day_of_week).
    """
    delta = (scheduled_date - semester_start).days
    week = max(1, delta // 7 + 1)
    dow = scheduled_date.weekday()  # 0=Monday
    return week, dow + 1


def time_to_minutes(t: str) -> int:
    """Convert 'HH:MM' to total minutes since midnight."""
    parts = t.split(":")
    return int(parts[0]) * 60 + int(parts[1])


def compute_position_pct(start_time: str, end_time: str, display_start: str, display_end: str) -> dict:
    """Calculate top% and height% for a block on the timeline.

    Returns {"top_pct": float, "height_pct": float}.
    """
    total = time_to_minutes(display_end) - time_to_minutes(display_start)
    if total <= 0:
        return {"top_pct": 0, "height_pct": 5}
    top = time_to_minutes(start_time) - time_to_minutes(display_start)
    h = time_to_minutes(end_time) - time_to_minutes(start_time)
    return {
        "top_pct": round(max(0, top) / total * 100, 2),
        "height_pct": round(max(1, h) / total * 100, 2),
    }
