"""
Excel course schedule parser.

Supports:
  - .xls  (xlrd)  — the old binary format
  - .xlsx (openpyxl) — the modern XML format

Parses a grid-format course schedule exported from Chinese university systems.
"""
import re
import io
from dataclasses import dataclass, field


# ── Data classes ───────────────────────────────
@dataclass
class ParsedSession:
    """A single parsed course session from one cell."""
    course_name: str
    teacher: str | None
    day_of_week: int          # 1=Monday … 7=Sunday
    period_start: int
    period_end: int
    classroom: str | None
    weeks: str                # normalised: "1-16" or "1,3,5" or "8,10,12"
    task_type: str | None = None   # "lab" / "discussion" / "exam" — set when name has (实验) etc.


@dataclass
class CellConflict:
    """Two or more courses occupying the same time slot."""
    day_of_week: int
    period_start: int
    period_end: int
    courses: list[ParsedSession] = field(default_factory=list)


@dataclass
class ParseResult:
    detected_format: str                     # "grid"
    weekday_columns_found: int
    period_rows_found: int
    total_parsed: int
    sessions: list[ParsedSession] = field(default_factory=list)
    conflicts: list[CellConflict] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


# ── Weekday & period detection ─────────────────
WEEKDAY_NAMES: dict[str, int] = {
    # Chinese full / short
    "周一":1,"星期一": 1, "周二": 2,    "星期二": 2, "周三": 3,    "星期三": 3,
    "周四": 4,    "星期四": 4, "周五": 5,    "星期五": 5,
    "周六": 6,    "星期六": 6, "周日": 7,    "星期日": 7,
    # English
    "monday": 1, "mon": 1,    "tuesday": 2, "tue": 2,  "tues": 2,
    "wednesday": 3, "wed": 3, "thursday": 4, "thu": 4, "thur": 4, "thurs": 4,
    "friday": 5, "fri": 5,    "saturday": 6, "sat": 6,
    "sunday": 7, "sun": 7,
}

PERIOD_PATTERN = re.compile(
    r"第?\s*(\d+)\s*[,，\-—]\s*(\d+)\s*节",  # "第1,2节" "第3-4节" "1-2节"
)

# ── Task suffix detection ──────────────────────
# Course names like "人工智能导论(实验)" indicate a lab/discussion linked to the base course.
TASK_SUFFIX_MAP: dict[str, str] = {
    "实验": "lab",
    "研讨": "discussion",
    "考试": "exam",
}
TASK_SUFFIX_PATTERN = re.compile(r"(.+?)（(.+?)）$|(.+?)\((.+?)\)$")


def _extract_task_type(name: str) -> tuple[str, str | None]:
    """Split '人工智能导论(实验)' → ('人工智能导论', 'lab').
    Returns the original name and None if no suffix detected.
    """
    m = TASK_SUFFIX_PATTERN.match(name.strip())
    if m:
        # Group 1/2 for Chinese brackets （）, Group 3/4 for ASCII brackets ()
        base = (m.group(1) or m.group(3)).strip()
        suffix = (m.group(2) or m.group(4)).strip()
        task_type = TASK_SUFFIX_MAP.get(suffix)
        if task_type:
            return base, task_type
    return name.strip(), None


# ── Cell content parsing ───────────────────────
# Pattern: teacher_name[week_info]周[room_suffix]
# Examples:
#   吴锐[7-16]周正心332
#   韩秀琴[13-16]周实习工厂
#   范洪波[5-8]周，雷稚蔷[9-12]周|正心42   ← room after second pipe
#   韩秀琴[1]周正心11，[2-16]周实习工厂     ← multi-segment same teacher
#   徐冰[7-12]单周G712                      ← odd-week marker
#   吴锐[7-12双]周G712                      ← even-week marker
#   李刚[3-16]周，闫生[1，2]周|风雨操场健身房 ← multi-teacher
SEGMENT_PATTERN = re.compile(
    r"([^\[\]]*?)"                        # teacher name (greedy-but-not-too-greedy)
    r"\["                                 # literal [
    r"([^\]]+)"                           # week expression
    r"\]"                                 # literal ]
    r"(?:单|双)?\s*周?\s*"                # optional 单/双, optional 周
    r"([^\[\]，,\|]*?)"                   # room (everything until next segment or end)
    r"(?=\s*[，,]\s*[^\[\]，,\|]+\[|\s*\|?\s*$)"  # lookahead: next segment or end
)

# Simpler fallback: split the whole info part by segments
SIMPLE_SEGMENT_RE = re.compile(
    r"([^\[\]]*?)\[([^\]]+)\](?:单|双)?\s*周?\s*(\S*)"
)


def _detect_weekday(text: str) -> int | None:
    """Try to match a weekday name. Return 1-7 or None."""
    cleaned = str(text).strip().lower().rstrip(".")
    return WEEKDAY_NAMES.get(cleaned)


def _detect_period(text: str) -> tuple[int, int] | None:
    """Try to match a period label. Return (start, end) or None."""
    m = PERIOD_PATTERN.search(str(text).strip())
    if m:
        return int(m.group(1)), int(m.group(2))
    return None


def _normalise_weeks(raw: str) -> str:
    """Convert any week expression into our standard format.

    Input → Output:
        "7-16"     → "7-16"
        "1"        → "1"
        "7-12双"   → "8,10,12"   (even weeks in range)
        "7-12单"   → "7,9,11"    (odd weeks in range)
        "6，7，9，10" → "6,7,9,10"  (Chinese comma)
        "1，2"     → "1,2"
    """
    raw = str(raw).strip()
    # Replace Chinese commas
    raw = raw.replace("，", ",")

    # Check for odd/even marker
    even = "双" in raw
    odd = "单" in raw
    raw = raw.replace("双", "").replace("单", "").strip()

    if "-" in raw:
        parts = raw.split("-")
        if len(parts) == 2 and parts[0].strip().isdigit() and parts[1].strip().isdigit():
            start, end = int(parts[0].strip()), int(parts[1].strip())
            if even:
                # Even weeks: start from first even >= start
                first = start if start % 2 == 0 else start + 1
                return ",".join(str(w) for w in range(first, end + 1, 2))
            elif odd:
                first = start if start % 2 == 1 else start + 1
                return ",".join(str(w) for w in range(first, end + 1, 2))
            return f"{start}-{end}"

    if "," in raw:
        nums = [w.strip() for w in raw.split(",") if w.strip().isdigit()]
        return ",".join(nums)

    if raw.strip().isdigit():
        return raw.strip()

    return raw  # fallback, keep as-is


def _parse_info_line(info_line: str) -> list[dict]:
    """Parse a single info line into one or more {teacher, weeks, room} dicts.

    Examples:
        "吴锐[7-16]周正心332"                    → [{teacher:吴锐, weeks:7-16, room:正心332}]
        "韩秀琴[1]周正心11，[2-16]周实习工厂"       → [{teacher:韩秀琴, weeks:1, room:正心11}, {teacher:韩秀琴, weeks:2-16, room:实习工厂}]
        "范洪波[5-8]周，雷稚蔷[9-12]周|正心42"    → [{teacher:范洪波, weeks:5-8, room:正心42}, {teacher:雷稚蔷, weeks:9-12, room:正心42}]
        "徐冰[7-12]单周G712"                      → [{teacher:徐冰, weeks:7,9,11, room:G712}]
        "李刚[3-16]周，闫生[1，2]周|风雨操场健身房" → [{teacher:李刚, weeks:3-16, room:风雨操场健身房}, {teacher:闫生, weeks:1,2, room:风雨操场健身房}]
    """
    results: list[dict] = []

    # Step 1: Extract shared room (after final |, if the last segment has no brackets)
    shared_room: str | None = None
    working = info_line
    if "|" in working:
        last_pipe = working.rindex("|")
        after_pipe = working[last_pipe + 1:].strip()
        if "[" not in after_pipe:
            shared_room = after_pipe
            working = working[:last_pipe].strip()

    # Step 2: Split by commas OUTSIDE brackets to get individual teacher segments
    # "崔文学[6，7，9，10]周格物213" → one segment (commas inside brackets)
    # "范洪波[5-8]周，雷稚蔷[9-12]周" → two segments (comma outside brackets)
    raw_segments = []
    buf = ""
    bracket_depth = 0
    for ch in working:
        if ch == "[":
            bracket_depth += 1
        elif ch == "]":
            bracket_depth -= 1
        elif ch in ("，", ",") and bracket_depth == 0:
            raw_segments.append(buf.strip())
            buf = ""
            continue
        buf += ch
    if buf.strip():
        raw_segments.append(buf.strip())

    if not raw_segments:
        raw_segments = [working]

    # Step 3: Handle continuation segments (second segment starts with [ )
    resolved = []
    last_teacher = ""
    for seg in raw_segments:
        if seg.startswith("["):
            # Continuation: same teacher, different week range
            resolved.append(f"{last_teacher}{seg}")
        else:
            resolved.append(seg)
            # Extract teacher name for possible continuation
            bracket_pos = seg.find("[")
            if bracket_pos > 0:
                last_teacher = seg[:bracket_pos].strip()

    # Step 4: Parse each resolved segment
    for seg in resolved:
        # Extract: teacher, [weeks], room
        m = re.match(r"([^\[]*)\[([^\]]+)\]\s*(?:单|双)?\s*周?\s*(.*)", seg)
        if m:
            teacher = m.group(1).strip()
            weeks_raw = m.group(2).strip()
            room = m.group(3).strip() if m.group(3).strip() else None

            # Detect odd/even marker in original segment
            if "单周" in seg:
                weeks_raw += "单"
            elif "双周" in seg:
                weeks_raw += "双"

            results.append({
                "teacher": teacher if teacher else None,
                "weeks": _normalise_weeks(weeks_raw),
                "room": room if room else shared_room,
            })
        else:
            # Fallback
            results.append({
                "teacher": seg.strip() if seg.strip() else None,
                "weeks": "1-18",
                "room": shared_room,
            })

    # If shared room wasn't consumed, apply to all
    if shared_room:
        for r in results:
            if not r.get("room"):
                r["room"] = shared_room

    return results


def _parse_cell(cell_text: str) -> list[ParsedSession]:
    """Parse a single cell's text into one or more ParsedSession objects.

    Cell format (newline-separated):
        课程名1
        教师[周次]周教室
        课程名2
        教师[周次]周教室

    Multi-segment teacher info uses Chinese commas:
        韩秀琴[1]周正心11，[2-16]周实习工厂

    Multi-teacher with shared room uses | as room separator:
        范洪波[5-8]周，雷稚蔷[9-12]周|正心42
    """
    results: list[ParsedSession] = []
    if not cell_text or not str(cell_text).strip():
        return results

    text = str(cell_text).strip()
    lines = [line.strip() for line in text.split("\n") if line.strip()]

    # Parse sequentially. A line with '[' is always an info line.
    # A line without '[' is either a course name or a standalone room.
    idx = 0
    while idx < len(lines):
        line = lines[idx].strip()
        idx += 1

        # Skip if it looks like an info line at the start (shouldn't happen normally)
        if "[" in line:
            # This is an info line without a preceding course name — odd data
            results.append(ParsedSession(
                course_name=line,
                teacher=None, day_of_week=0, period_start=0, period_end=0,
                classroom=None, weeks="1-18",
            ))
            continue

        # This line has no '[' — it's a course name
        course_name = line

        # Check for task suffix: (实验)/(研讨)/(考试)
        course_name, task_type = _extract_task_type(course_name)

        if idx >= len(lines):
            results.append(ParsedSession(
                course_name=course_name,
                teacher=None, day_of_week=0, period_start=0, period_end=0,
                classroom=None, weeks="1-18", task_type=task_type,
            ))
            break

        # Next line should be info (has '['), possibly followed by room line
        info_part = lines[idx].strip()
        idx += 1

        # If the "info" line has no '[' either, then our "course name" might
        # actually be part of a previous course's room, OR this is a course
        # without structured info. Treat it as another course name.
        if "[" not in info_part:
            # Both lines lack '[' → two course names in a row, no info
            # First line = course, save it; second line = next course, rewind
            results.append(ParsedSession(
                course_name=course_name,
                teacher=None, day_of_week=0, period_start=0, period_end=0,
                classroom=None, weeks="1-18", task_type=task_type,
            ))
            idx -= 1  # reprocess the second line as a new course name
            continue

        # Check if NEXT line is a room-only line
        # Room-only: no '[' AND short (< 20 chars) AND current info may need rooms
        if idx < len(lines) and "[" not in lines[idx] and len(lines[idx].strip()) < 20:
            # Check if any segments from info_part lack rooms
            trial_segments = _parse_info_line(info_part)
            needs_room = any(not seg.get("room") for seg in trial_segments)
            if needs_room:
                room_line = lines[idx].strip()
                idx += 1
                info_part = info_part + "|" + room_line

        segments = _parse_info_line(info_part)
        for seg in segments:
            results.append(ParsedSession(
                course_name=course_name,
                teacher=seg.get("teacher"),
                day_of_week=0,
                period_start=0,
                period_end=0,
                classroom=seg.get("room"),
                weeks=seg.get("weeks", "1-18"),
                task_type=task_type,
            ))

    return results


# ── Main entry point ───────────────────────────
def parse_excel(file_bytes: bytes, filename: str) -> ParseResult:
    """Parse an uploaded Excel file and return structured course data.

    Args:
        file_bytes: raw bytes of the uploaded file.
        filename: original filename (used to detect .xls vs .xlsx).

    Returns a ParseResult with detected sessions, conflicts, and errors.
    """
    result = ParseResult(detected_format="grid", weekday_columns_found=0, period_rows_found=0, total_parsed=0)

    # ── Load workbook ───────────────────────────
    is_xls = filename.lower().endswith(".xls") and not filename.lower().endswith(".xlsx")
    try:
        if is_xls:
            import xlrd
            wb = xlrd.open_workbook(file_contents=file_bytes)
            ws = wb.sheet_by_index(0)
            nrows, ncols = ws.nrows, ws.ncols

            def cell(r, c):
                return ws.cell_value(r, c)
        else:
            import openpyxl
            wb = openpyxl.load_workbook(io.BytesIO(file_bytes), read_only=True)
            ws = wb.active
            nrows, ncols = ws.max_row, ws.max_column

            def cell(r, c):
                # openpyxl is 1-indexed, xlrd is 0-indexed
                val = ws.cell(row=r + 1, column=c + 1).value
                return val if val is not None else ""
    except Exception as e:
        result.errors.append(f"Failed to read Excel file: {e}")
        return result

    # ── Step 1: Detect weekday columns (Row 1) ──
    # Try row index 1 (second row, after title)
    header_row = 1 if nrows > 1 else 0
    weekday_map: dict[int, int] = {}  # col_index → weekday_number (1-7)

    for c in range(ncols):
        val = str(cell(header_row, c)).strip()
        wd = _detect_weekday(val)
        if wd is not None:
            weekday_map[c] = wd

    if not weekday_map:
        result.errors.append(
            "No weekday headers found in row 2. "
            "Expected columns labeled 星期一/星期二/... or Mon/Tue/..."
        )
        return result

    result.weekday_columns_found = len(weekday_map)

    # ── Step 2: Detect period rows ──────────────
    period_rows: list[tuple[int, int, int, int]] = []  # (row_idx, period_start, period_end, col_index)
    for r in range(header_row + 1, nrows):
        # Check column 0 and column 1 for period labels
        for check_col in (1, 0):
            if check_col >= ncols:
                continue
            val = str(cell(r, check_col)).strip()
            pd = _detect_period(val)
            if pd is not None:
                period_rows.append((r, pd[0], pd[1], check_col))
                break

    if not period_rows:
        result.errors.append(
            "No period rows found. "
            "Expected rows with labels like '第1,2节' or '第3-4节' in column A or B."
        )
        return result

    result.period_rows_found = len(period_rows)

    # ── Step 3: Extract sessions from intersections ──
    sessions: list[ParsedSession] = []
    conflicts: list[CellConflict] = []

    for (row_idx, p_start, p_end, _) in period_rows:
        for col_idx, weekday in weekday_map.items():
            val = str(cell(row_idx, col_idx)).strip()
            if not val:
                continue

            cell_sessions = _parse_cell(val)
            if not cell_sessions:
                continue

            # Fill in day & period
            for cs in cell_sessions:
                cs.day_of_week = weekday
                cs.period_start = p_start
                cs.period_end = p_end

            if len(cell_sessions) > 1:
                conflicts.append(CellConflict(
                    day_of_week=weekday,
                    period_start=p_start,
                    period_end=p_end,
                    courses=list(cell_sessions),
                ))

            sessions.extend(cell_sessions)

    result.sessions = sessions
    result.conflicts = conflicts
    result.total_parsed = len(sessions)
    return result
