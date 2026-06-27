"""
Course management API — Excel import + CRUD + sessions + linked tasks.
"""
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form, status, Query
from sqlalchemy.orm import Session

from app.models import User, Course, CourseSession, Task, Semester, get_db
from app.api.deps import get_current_user
from app.services.excel_parser import parse_excel, ParsedSession, CellConflict
from app.services.import_service import save_imported_courses
from app.utils.date_utils import expand_weeks
from app.schemas.course import (
    ImportPreviewResponse, CourseGroupOut, ParsedSessionOut, CellConflictOut,
    SaveRequest, SaveResponse,
    CourseCreate, CourseUpdate, CourseDetail, CourseListItem, CourseListResponse,
    SessionCreate, SessionUpdate, SessionOut,
    TaskCreate, TaskOut, OverlapWarning,
)

router = APIRouter(prefix="/courses", tags=["Courses"])

DEFAULT_COLORS = [
    "#4F46E5", "#059669", "#D97706", "#DC2626", "#7C3AED",
    "#0891B2", "#BE185D", "#1D4ED8", "#A3E635", "#F59E0B",
]


# ── Helpers ────────────────────────────────────
def _get_owned_course(db: Session, course_id: int, user_id: int) -> Course:
    course = db.query(Course).filter(Course.id == course_id, Course.user_id == user_id).first()
    if not course:
        raise HTTPException(status_code=404, detail="Course not found")
    return course


def _get_owned_session(db: Session, session_id: int, course_id: int) -> CourseSession:
    s = db.query(CourseSession).filter(
        CourseSession.id == session_id, CourseSession.course_id == course_id
    ).first()
    if not s:
        raise HTTPException(status_code=404, detail="Session not found")
    return s


def _detect_overlaps(db: Session, semester_id: int, day: int, p_start: int,
                     p_end: int, weeks: str, exclude_course_id: int | None = None) -> list:
    """Find sessions that overlap in time (same day + period intersection + week intersection).
    Room is ignored — any time overlap is a conflict regardless of location."""
    candidates = (
        db.query(CourseSession)
        .join(Course)
        .filter(
            Course.semester_id == semester_id,
            CourseSession.day_of_week == day,
            CourseSession.period_start <= p_end,
            CourseSession.period_end >= p_start,
        )
    )
    if exclude_course_id:
        candidates = candidates.filter(CourseSession.course_id != exclude_course_id)

    new_weeks = set(expand_weeks(weeks))
    warnings = []
    for s in candidates.all():
        existing_weeks = set(expand_weeks(s.weeks))
        if new_weeks & existing_weeks:
            warnings.append(OverlapWarning(
                type="time_overlap",
                with_course_name=s.course.name,
                with_session_id=s.id,
                day_of_week=day,
                period_start=p_start,
                period_end=p_end,
            ))
    return warnings


def _course_detail(db: Session, course: Course) -> CourseDetail:
    """Build a CourseDetail response including overlap warnings for all sessions."""
    all_warnings = []
    for s in course.sessions:
        all_warnings.extend(
            _detect_overlaps(db, course.semester_id, s.day_of_week,
                           s.period_start, s.period_end, s.weeks,
                           exclude_course_id=course.id)
        )
    return CourseDetail(
        id=course.id,
        name=course.name,
        teacher=course.teacher,
        course_type=course.course_type,
        color=course.color,
        semester_id=course.semester_id,
        sessions=[SessionOut.model_validate(s) for s in course.sessions],
        tasks=[TaskOut.model_validate(t) for t in (course.tasks or [])],
        warnings=all_warnings,
    )


# ── Import endpoints ───────────────────────────
@router.post("/import/preview", response_model=ImportPreviewResponse)
async def import_preview(
    file: UploadFile = File(...),
    semester_id: int = Form(...),
    current_user: User = Depends(get_current_user),
):
    """Upload .xls/.xlsx grid-format schedule for preview."""
    if not file.filename:
        raise HTTPException(status_code=400, detail="No file provided")
    ext = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
    if ext not in ("xls", "xlsx"):
        raise HTTPException(status_code=400, detail=f"Unsupported file type: .{ext}")
    contents = await file.read()
    if len(contents) > 10 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File too large (max 10 MB)")

    result = parse_excel(contents, file.filename)
    courses = _group_courses(result.sessions)
    conflicts_out = [
        CellConflictOut(day_of_week=c.day_of_week, period_start=c.period_start,
                        period_end=c.period_end,
                        courses=[ParsedSessionOut(course_name=s.course_name, teacher=s.teacher,
                            day_of_week=s.day_of_week, period_start=s.period_start,
                            period_end=s.period_end, classroom=s.classroom, weeks=s.weeks)
                            for s in c.courses])
        for c in result.conflicts
    ]
    return ImportPreviewResponse(
        detected_format=result.detected_format,
        weekday_columns_found=result.weekday_columns_found,
        period_rows_found=result.period_rows_found,
        total_parsed=result.total_parsed,
        courses=courses, conflicts=conflicts_out, errors=result.errors,
    )


@router.post("/import/save", response_model=SaveResponse, status_code=status.HTTP_201_CREATED)
def import_save(data: SaveRequest, db: Session = Depends(get_db),
                current_user: User = Depends(get_current_user)):
    """Save preview data to database."""
    return save_imported_courses(db, current_user, data)


# ── Course CRUD ────────────────────────────────
@router.get("", response_model=CourseListResponse)
def list_courses(
    semester_id: int = Query(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List all courses in a semester."""
    courses = (
        db.query(Course)
        .filter(Course.semester_id == semester_id, Course.user_id == current_user.id)
        .order_by(Course.name)
        .all()
    )
    items = [
        CourseListItem(id=c.id, name=c.name, teacher=c.teacher,
                       course_type=c.course_type, color=c.color,
                       session_count=len(c.sessions) if c.sessions else 0,
                       task_count=len(c.tasks) if c.tasks else 0)
        for c in courses
    ]
    return CourseListResponse(courses=items)


@router.get("/{course_id}", response_model=CourseDetail)
def get_course(course_id: int, db: Session = Depends(get_db),
               current_user: User = Depends(get_current_user)):
    """Get course with sessions, tasks, and overlap warnings."""
    course = _get_owned_course(db, course_id, current_user.id)
    return _course_detail(db, course)


@router.post("", response_model=CourseDetail, status_code=status.HTTP_201_CREATED)
def create_course(data: CourseCreate, db: Session = Depends(get_db),
                  current_user: User = Depends(get_current_user)):
    """Create a course. Only name + semester_id are required."""
    # Check uniqueness
    existing = db.query(Course).filter(
        Course.name == data.name.strip(),
        Course.semester_id == data.semester_id,
        Course.user_id == current_user.id,
    ).first()
    if existing:
        raise HTTPException(status_code=409, detail=f"Course '{data.name}' already exists in this semester")

    # Verify semester belongs to user
    semester = db.query(Semester).filter(
        Semester.id == data.semester_id, Semester.user_id == current_user.id
    ).first()
    if not semester:
        raise HTTPException(status_code=404, detail="Semester not found")

    # Auto-assign color
    color = data.color
    if not color:
        count = db.query(Course).filter(Course.semester_id == data.semester_id).count()
        color = DEFAULT_COLORS[count % len(DEFAULT_COLORS)]

    course = Course(
        name=data.name.strip(),
        teacher=data.teacher,
        course_type=data.course_type,
        color=color,
        semester_id=data.semester_id,
        user_id=current_user.id,
    )
    db.add(course)
    db.flush()

    # Create initial sessions
    for s in data.sessions:
        if not s.is_valid_period:
            raise HTTPException(status_code=422, detail="period_start must be <= period_end")
        db.add(CourseSession(
            course_id=course.id, day_of_week=s.day_of_week,
            period_start=s.period_start, period_end=s.period_end,
            classroom=s.classroom, weeks=s.weeks,
        ))

    db.commit()
    db.refresh(course)
    return _course_detail(db, course)


@router.patch("/{course_id}", response_model=CourseDetail)
def update_course(course_id: int, data: CourseUpdate, db: Session = Depends(get_db),
                  current_user: User = Depends(get_current_user)):
    """Update course metadata. All fields optional."""
    course = _get_owned_course(db, course_id, current_user.id)

    update_data = data.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        if value is not None:
            if key == "name":
                value = value.strip()
                # Check uniqueness if name changed
                if value != course.name:
                    dup = db.query(Course).filter(
                        Course.name == value, Course.semester_id == course.semester_id,
                        Course.user_id == current_user.id, Course.id != course_id,
                    ).first()
                    if dup:
                        raise HTTPException(status_code=409, detail="Course name already exists")
            setattr(course, key, value)

    db.commit()
    db.refresh(course)
    return _course_detail(db, course)


@router.delete("/{course_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_course(course_id: int, db: Session = Depends(get_db),
                  current_user: User = Depends(get_current_user)):
    """Delete course. Cascades to sessions and linked tasks."""
    course = _get_owned_course(db, course_id, current_user.id)
    db.delete(course)
    db.commit()


# ── Session CRUD ───────────────────────────────
@router.post("/{course_id}/sessions", response_model=SessionOut, status_code=status.HTTP_201_CREATED)
def add_session(course_id: int, data: SessionCreate, db: Session = Depends(get_db),
                current_user: User = Depends(get_current_user)):
    """Add a time block to a course."""
    course = _get_owned_course(db, course_id, current_user.id)
    if not data.is_valid_period:
        raise HTTPException(status_code=422, detail="period_start must be <= period_end")

    s = CourseSession(
        course_id=course.id, day_of_week=data.day_of_week,
        period_start=data.period_start, period_end=data.period_end,
        classroom=data.classroom, weeks=data.weeks,
    )
    db.add(s)
    db.commit()
    db.refresh(s)
    return SessionOut.model_validate(s)


@router.patch("/{course_id}/sessions/{session_id}", response_model=SessionOut)
def update_session(course_id: int, session_id: int, data: SessionUpdate,
                   db: Session = Depends(get_db),
                   current_user: User = Depends(get_current_user)):
    """Update a session's time, room, or weeks."""
    _get_owned_course(db, course_id, current_user.id)
    s = _get_owned_session(db, session_id, course_id)

    update_data = data.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        if value is not None:
            setattr(s, key, value)
    if s.period_start > s.period_end:
        raise HTTPException(status_code=422, detail="period_start must be <= period_end")

    db.commit()
    db.refresh(s)
    return SessionOut.model_validate(s)


@router.delete("/{course_id}/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_session(course_id: int, session_id: int, db: Session = Depends(get_db),
                   current_user: User = Depends(get_current_user)):
    """Delete a session."""
    _get_owned_course(db, course_id, current_user.id)
    s = _get_owned_session(db, session_id, course_id)
    db.delete(s)
    db.commit()


# ── Linked Task CRUD ───────────────────────────
@router.post("/{course_id}/tasks", response_model=TaskOut, status_code=status.HTTP_201_CREATED)
def add_task(course_id: int, data: TaskCreate, db: Session = Depends(get_db),
             current_user: User = Depends(get_current_user)):
    """Add a task linked to a course. Supports period-based and clock-based forms."""
    from datetime import time as dt_time
    course = _get_owned_course(db, course_id, current_user.id)

    # Resolve timing: scheduled_date → week_number + day_of_week
    week = data.week_number
    dow = data.day_of_week
    start_t = None
    end_t = None

    semester = course.semester
    if data.scheduled_date and semester:
        from app.utils.time_utils import compute_week_and_day
        w, d = compute_week_and_day(data.scheduled_date, semester.start_date)
        week = week or w
        dow = dow or d

    if data.start_time:
        parts = data.start_time.split(":")
        start_t = dt_time(int(parts[0]), int(parts[1]))
    if data.end_time:
        parts = data.end_time.split(":")
        end_t = dt_time(int(parts[0]), int(parts[1]))

    task = Task(
        title=f"[{data.task_type}] {course.name}",
        task_type=data.task_type,
        course_id=course.id,
        day_of_week=dow,
        period_start=data.period_start,
        period_end=data.period_end,
        classroom=data.classroom,
        week_number=week,
        scheduled_date=data.scheduled_date,
        start_time=start_t,
        end_time=end_t,
        semester_id=course.semester_id,
        user_id=current_user.id,
    )
    db.add(task)
    db.commit()
    db.refresh(task)
    return TaskOut.model_validate(task)


@router.patch("/tasks/{task_id}", response_model=TaskOut)
def update_task(task_id: int, data: TaskCreate, db: Session = Depends(get_db),
                current_user: User = Depends(get_current_user)):
    """Update a linked task."""
    task = db.query(Task).filter(Task.id == task_id, Task.user_id == current_user.id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")

    update_data = data.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        setattr(task, key, value)
    # Regenerate title from task_type + course name
    if task.course:
        task.title = f"[{task.task_type}] {task.course.name}"
    db.commit()
    db.refresh(task)
    return TaskOut.model_validate(task)


@router.delete("/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(task_id: int, db: Session = Depends(get_db),
                current_user: User = Depends(get_current_user)):
    """Delete a linked task."""
    task = db.query(Task).filter(Task.id == task_id, Task.user_id == current_user.id).first()
    if not task:
        raise HTTPException(status_code=404, detail="Task not found")
    db.delete(task)
    db.commit()


# ── (kept from original) ───────────────────────
def _group_courses(sessions: list[ParsedSession]) -> list[CourseGroupOut]:
    """Group parsed sessions by course name for the preview response."""
    groups: dict[str, dict] = {}
    for s in sessions:
        key = s.course_name
        if key not in groups:
            groups[key] = {"teacher": s.teacher, "sessions": []}
        groups[key]["sessions"].append(ParsedSessionOut(
            course_name=s.course_name, teacher=s.teacher,
            day_of_week=s.day_of_week, period_start=s.period_start,
            period_end=s.period_end, classroom=s.classroom, weeks=s.weeks,
            task_type=s.task_type,
        ))
        if s.teacher and not groups[key]["teacher"]:
            groups[key]["teacher"] = s.teacher
    return [
        CourseGroupOut(course_name=name, teacher=info["teacher"],
                       sessions=info["sessions"], dedup_status="new")
        for name, info in groups.items()
    ]
