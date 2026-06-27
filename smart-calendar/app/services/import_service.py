"""
Import service — deduplication, conflict resolution, and saving parsed courses.
"""
from sqlalchemy.orm import Session

from app.models import Course, CourseSession, Task, User
from app.schemas.course import SaveRequest, SaveResponse, CourseGroupOut


# Default colour palette — round-robin assigned to courses without explicit colour
DEFAULT_COLORS = [
    "#4F46E5", "#059669", "#D97706", "#DC2626", "#7C3AED",
    "#0891B2", "#BE185D", "#1D4ED8", "#A3E635", "#F59E0B",
]


def save_imported_courses(
    db: Session,
    user: User,
    data: SaveRequest,
) -> SaveResponse:
    """Apply dedup rules and save parsed courses. Splits task-type sessions into Tasks."""
    """Apply dedup rules and save parsed courses to the database.

    Steps:
      1. Resolve conflicts (user may drop some courses from multi-course cells)
      2. For each course group, check existing records
      3. Apply dedup resolution: skip / replace / merge
      4. Create Course + CourseSession records
    """
    response = SaveResponse(courses_created=0, sessions_created=0, courses_skipped=0, conflicts_preserved=0)
    color_index = 0

    # ── 1. Build conflict resolution map ────────
    # conflict_resolutions: {"0": "keep_all", "1": "keep_1"}
    # For conflicts with "keep_N": only keep the Nth course (0-indexed)
    kept_session_keys: set[tuple] = set()  # (course_name, day, p_start, p_end, weeks, room)

    # By default, keep all sessions. Apply filters.
    for cg in data.courses:
        for s in cg.sessions:
            kept_session_keys.add(_session_key(s))

    # ── 2. Build course_type map ────────────────
    type_map: dict[str, str] = {}
    color_map: dict[str, str] = {}
    for ct in data.course_types:
        type_map[ct.course_name] = ct.course_type
        if ct.color:
            color_map[ct.course_name] = ct.color

    # ── 3. Process each course group ────────────
    for group in data.courses:
        dedup_action = data.dedup_resolutions.get(group.course_name, "merge")

        if dedup_action == "skip":
            response.courses_skipped += len(group.sessions)
            continue

        course_type = type_map.get(group.course_name, "必修课")
        assigned_color = color_map.get(group.course_name)

        # Find existing course
        existing = (
            db.query(Course)
            .filter(
                Course.name == group.course_name,
                Course.semester_id == data.semester_id,
                Course.user_id == user.id,
            )
            .first()
        )

        if dedup_action == "replace" and existing:
            # Delete existing sessions, replace with new ones
            db.query(CourseSession).filter(CourseSession.course_id == existing.id).delete()
            db.flush()
            existing.teacher = group.teacher
            existing.course_type = course_type
            if assigned_color:
                existing.color = assigned_color
            sc, tc = _add_sessions(db, existing, group.sessions, user.id)
            response.sessions_created += sc
            response.tasks_created += tc

        elif existing:
            # Merge: only add sessions that don't already exist
            existing_sessions = _get_existing_session_keys(db, existing.id)
            sc, tc = 0, 0
            for s in group.sessions:
                if _session_key(s) not in existing_sessions:
                    # Add single session (let _add_sessions handle task_type)
                    s_list = [s]
                    s_c, t_c = _add_sessions(db, existing, s_list, user.id)
                    sc += s_c; tc += t_c
            if sc + tc > 0:
                response.sessions_created += sc
                response.tasks_created += tc
            else:
                response.courses_skipped += len(group.sessions)
            # Update teacher if provided
            if group.teacher and not existing.teacher:
                existing.teacher = group.teacher

        else:
            # New course
            if not assigned_color:
                assigned_color = DEFAULT_COLORS[color_index % len(DEFAULT_COLORS)]
                color_index += 1
            course = Course(
                name=group.course_name,
                teacher=group.teacher,
                course_type=course_type,
                color=assigned_color,
                semester_id=data.semester_id,
                user_id=user.id,
            )
            db.add(course)
            db.flush()
            sc, tc = _add_sessions(db, course, group.sessions, user.id)
            response.courses_created += 1
            response.sessions_created += sc
            response.tasks_created += tc

    # Merge adjacent sessions for each course
    all_courses = db.query(Course).filter(
        Course.semester_id == data.semester_id,
        Course.user_id == user.id,
    ).all()
    for course in all_courses:
        merge_adjacent_sessions(db, course.id)
        merge_adjacent_tasks(db, course.id)

    db.commit()
    return response


# ── Internal helpers ────────────────────────────
TASK_TYPE_LABELS = {"lab": "实验", "discussion": "研讨", "exam": "考试"}


def _session_key(s) -> tuple:
    return (s.day_of_week, s.period_start, s.period_end, s.weeks, s.classroom or "")


def _get_existing_session_keys(db: Session, course_id: int) -> set[tuple]:
    rows = db.query(CourseSession).filter(CourseSession.course_id == course_id).all()
    return {(r.day_of_week, r.period_start, r.period_end, r.weeks, r.classroom or "") for r in rows}


def _add_session(db: Session, course: Course, s) -> None:
    db.add(CourseSession(
        course_id=course.id, day_of_week=s.day_of_week,
        period_start=s.period_start, period_end=s.period_end,
        classroom=s.classroom, weeks=s.weeks,
    ))


def _add_sessions(db: Session, course: Course, sessions: list, user_id: int) -> tuple[int, int]:
    """Add regular sessions and task-type sessions. Returns (session_count, task_count)."""
    from app.utils.date_utils import expand_weeks
    s_count, t_count = 0, 0
    for s in sessions:
        if getattr(s, "task_type", None):
            label = TASK_TYPE_LABELS.get(s.task_type, s.task_type)
            title = f"[{label}：{course.name}]"
            for week in expand_weeks(s.weeks):
                db.add(Task(
                    title=title, task_type=s.task_type, course_id=course.id,
                    day_of_week=s.day_of_week, period_start=s.period_start,
                    period_end=s.period_end, classroom=s.classroom,
                    week_number=week, semester_id=course.semester_id, user_id=user_id,
                ))
                t_count += 1
        else:
            _add_session(db, course, s)
            s_count += 1
    # Flush so new sessions have IDs before merging
    db.flush()
    return s_count, t_count


def merge_adjacent_sessions(db: Session, course_id: int) -> int:
    """Merge sessions of the same course that share the same day, classroom, and weeks,
    and have consecutive or overlapping period ranges.

    Returns the number of sessions removed (merged away).
    """
    from app.models.course_session import CourseSession
    sessions = db.query(CourseSession).filter(
        CourseSession.course_id == course_id
    ).order_by(
        CourseSession.day_of_week, CourseSession.classroom, CourseSession.weeks, CourseSession.period_start
    ).all()

    removed = 0
    i = 0
    while i < len(sessions):
        j = i + 1
        while j < len(sessions):
            a, b = sessions[i], sessions[j]
            if (a.day_of_week == b.day_of_week
                and (a.classroom or "") == (b.classroom or "")
                and a.weeks == b.weeks
                and b.period_start <= a.period_end + 1):   # adjacent or overlapping
                # Merge b into a
                a.period_end = max(a.period_end, b.period_end)
                db.delete(b)
                sessions.pop(j)
                removed += 1
            else:
                break
            # Don't increment j — sessions shifted after pop
        i += 1

    return removed


def merge_adjacent_tasks(db: Session, course_id: int) -> int:
    """Merge tasks of the same course that share the same day, task_type, classroom,
    week_number, and have consecutive period ranges.

    Returns the number of tasks removed (merged away).
    """
    tasks = db.query(Task).filter(
        Task.course_id == course_id
    ).order_by(
        Task.day_of_week, Task.classroom, Task.week_number, Task.period_start
    ).all()

    removed = 0
    i = 0
    while i < len(tasks):
        j = i + 1
        while j < len(tasks):
            a, b = tasks[i], tasks[j]
            if (a.day_of_week == b.day_of_week
                and (a.classroom or "") == (b.classroom or "")
                and a.week_number == b.week_number
                and a.task_type == b.task_type
                and b.period_start <= (a.period_end or 0) + 1):
                a.period_end = max(a.period_end or 0, b.period_end or 0)
                db.delete(b)
                tasks.pop(j)
                removed += 1
            else:
                break
        i += 1

    return removed
