"""
Semester management API — CRUD + activation + buffer calendar view.
"""
from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, status, Query
from sqlalchemy.orm import Session

from app.models import User, Semester, Course, Task, get_db
from app.models.course_session import CourseSession
from app.api.deps import get_current_user
from app.schemas.semester import (
    SemesterCreate,
    SemesterUpdate,
    SemesterResponse,
    SemesterListResponse,
    SemesterActivateResponse,
)
from app.utils.date_utils import dates_in_range

router = APIRouter(prefix="/semesters", tags=["Semesters"])


def _resolve_event_time(semester, period_start, period_end, start_time, end_time) -> tuple[str | None, str | None]:
    """Resolve clock times for a calendar event. Uses explicit times if set, otherwise period_schedule."""
    if start_time and end_time:
        return start_time.strftime("%H:%M"), end_time.strftime("%H:%M")
    if period_start and period_end and semester and semester.period_schedule:
        from app.utils.time_utils import resolve_time_from_periods
        return resolve_time_from_periods(period_start, period_end, semester.period_schedule)
    return None, None


# ── Helpers ────────────────────────────────────
def _build_response(semester: Semester, was_trimmed: bool = False, trimmed_message: str | None = None) -> SemesterResponse:
    """Build a SemesterResponse with computed counts."""
    return SemesterResponse(
        id=semester.id,
        name=semester.name,
        semester_type=semester.semester_type,
        start_date=semester.start_date,
        end_date=semester.end_date,
        total_weeks=semester.total_weeks,
        is_active=semester.is_active,
        current_week=semester.current_week,
        display_time_range=semester.display_time_range,
        period_schedule=semester.period_schedule,
        was_trimmed=was_trimmed,
        trimmed_message=trimmed_message,
        course_count=semester.courses.__len__() if semester.courses is not None else 0,
        task_count=semester.tasks.__len__() if semester.tasks is not None else 0,
        created_at=semester.created_at,
    )


def _check_overlap(
    db: Session, user_id: int, start: date, end: date, exclude_id: int | None = None
) -> bool:
    """Return True if any semester for this user overlaps [start, end].

    Computed in Python since each user has at most ~10 semesters — no perf concern.
    Overlap condition: existing.start <= new.end AND existing.end >= new.start
    """
    candidates = db.query(Semester).filter(
        Semester.user_id == user_id,
        Semester.semester_type == "semester",   # breaks don't block creation
    )
    if exclude_id is not None:
        candidates = candidates.filter(Semester.id != exclude_id)

    for sem in candidates.all():
        if sem.start_date <= end and sem.end_date >= start:
            return True
    return False


# ── Endpoints ──────────────────────────────────
@router.post("", response_model=SemesterResponse, status_code=status.HTTP_201_CREATED)
def create_semester(
    data: SemesterCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Create a new semester. First semester is auto-activated. Overlaps auto-trimmed."""
    was_trimmed = False
    trimmed_msg = None
    start_date = data.start_date
    total_weeks = data.total_weeks

    if data.semester_type == "semester":
        from app.utils.date_utils import semester_end_date
        # Auto-trim: push start_date forward past any overlapping semesters
        candidates = db.query(Semester).filter(
            Semester.user_id == current_user.id,
            Semester.semester_type == "semester",
        ).order_by(Semester.start_date).all()

        for other in candidates:
            other_end = other.end_date
            end = semester_end_date(start_date, total_weeks)
            if start_date <= other_end and end >= other.start_date:
                # Overlap detected — push start_date after other
                new_start = other_end + timedelta(days=1)
                delta = (new_start - start_date).days
                start_date = new_start
                total_weeks = max(1, total_weeks - max(0, delta // 7))
                was_trimmed = True
                trimmed_msg = f"与「{other.name}」重叠，已自动调整起始日期"

        if total_weeks < 1:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="日期范围已被现有学期完全覆盖",
            )

    existing_count = db.query(Semester).filter(
        Semester.user_id == current_user.id
    ).count()
    is_first = existing_count == 0

    semester = Semester(
        name=data.name.strip(),
        semester_type=data.semester_type,
        start_date=start_date,
        total_weeks=total_weeks,
        is_active=True if is_first else data.is_active,
        user_id=current_user.id,
    )

    if semester.is_active:
        _deactivate_all(db, current_user.id)

    db.add(semester)
    db.commit()
    db.refresh(semester)
    return _build_response(semester, was_trimmed=was_trimmed, trimmed_message=trimmed_msg)


@router.get("", response_model=SemesterListResponse)
def list_semesters(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """List all semesters for the current user. Active first, then newest."""
    semesters = (
        db.query(Semester)
        .filter(Semester.user_id == current_user.id)
        .order_by(Semester.is_active.desc(), Semester.created_at.desc())
        .all()
    )
    return SemesterListResponse(
        semesters=[_build_response(s) for s in semesters]
    )


@router.get("/{semester_id}", response_model=SemesterResponse)
def get_semester(
    semester_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Get a single semester with course/task counts."""
    semester = _get_owned_semester(db, semester_id, current_user.id)
    return _build_response(semester)


@router.patch("/{semester_id}", response_model=SemesterResponse)
def update_semester(
    semester_id: int,
    data: SemesterUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Update semester fields. Cannot set active=False on the only semester."""
    semester = _get_owned_semester(db, semester_id, current_user.id)

    # Track if we need to check overlap
    new_start = data.start_date if data.start_date is not None else semester.start_date
    new_weeks = data.total_weeks if data.total_weeks is not None else semester.total_weeks
    new_type = data.semester_type if data.semester_type is not None else semester.semester_type

    if new_type == "semester":
        from app.utils.date_utils import semester_end_date
        end = semester_end_date(new_start, new_weeks)
        if _check_overlap(db, current_user.id, new_start, end, exclude_id=semester_id):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Date range overlaps with another semester",
            )

    # Cannot deactivate the only semester
    if data.is_active is False:
        count = db.query(Semester).filter(
            Semester.user_id == current_user.id
        ).count()
        if count == 1:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="Cannot deactivate the only semester",
            )

    # Apply updates
    update_data = data.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        if key == "name" and value is not None:
            value = value.strip()
        setattr(semester, key, value)

    # If activating, deactivate others
    if update_data.get("is_active"):
        _deactivate_all(db, current_user.id, exclude_id=semester_id)
        semester.is_active = True

    db.commit()
    db.refresh(semester)
    return _build_response(semester)


@router.delete("/{semester_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_semester(
    semester_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Delete a semester. Cascades to courses, sessions, and tasks."""
    semester = _get_owned_semester(db, semester_id, current_user.id)
    was_active = semester.is_active

    # Use raw SQL DELETE so the database handles CASCADE directly.
    # ORM's db.delete() tries to SET NULL on child FKs first, which fails
    # because semester_id is NOT NULL on courses/tasks.
    from sqlalchemy import delete as sql_delete
    db.execute(sql_delete(Semester).where(Semester.id == semester_id))
    db.commit()

    # Auto-activate the most recent remaining semester
    if was_active:
        remaining = (
            db.query(Semester)
            .filter(Semester.user_id == current_user.id)
            .order_by(Semester.created_at.desc())
            .first()
        )
        if remaining:
            remaining.is_active = True
            db.commit()


@router.post("/{semester_id}/activate", response_model=SemesterActivateResponse)
def activate_semester(
    semester_id: int,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Set this semester as active. Deactivates the previously active one."""
    semester = _get_owned_semester(db, semester_id, current_user.id)

    previously_active = (
        db.query(Semester)
        .filter(
            Semester.user_id == current_user.id,
            Semester.is_active == True,
            Semester.id != semester_id,
        )
        .first()
    )

    _deactivate_all(db, current_user.id)
    semester.is_active = True
    db.commit()
    db.refresh(semester)

    return SemesterActivateResponse(
        activated=_build_response(semester),
        deactivated=previously_active.id if previously_active else None,
    )


@router.get("/{semester_id}/calendar")
def semester_calendar(
    semester_id: int,
    buffer_weeks: int = Query(2, ge=0, le=4, description="Weeks to extend before and after"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """Return events for a semester, with optional ±N week buffer.

    The buffer pulls data from adjacent semesters for seamless transitions.
    Each event includes a `source_semester_id` so the frontend can color-code.
    """
    semester = _get_owned_semester(db, semester_id, current_user.id)

    # 1. Calculate display range
    actual_start = semester.start_date - timedelta(weeks=buffer_weeks)
    actual_end = semester.end_date + timedelta(weeks=buffer_weeks)

    # 2. Find adjacent semesters
    prev_sem = (
        db.query(Semester)
        .filter(Semester.user_id == current_user.id, Semester.start_date < semester.start_date)
        .order_by(Semester.start_date.desc())
        .first()
    )
    next_sem = (
        db.query(Semester)
        .filter(Semester.user_id == current_user.id, Semester.start_date > semester.start_date)
        .order_by(Semester.start_date.asc())
        .first()
    )

    # 3. Collect courses (sessions) and tasks from all relevant semesters
    relevant_ids = [semester.id]
    if prev_sem:
        relevant_ids.append(prev_sem.id)
    if next_sem:
        relevant_ids.append(next_sem.id)

    sessions = (
        db.query(CourseSession)
        .join(Course)
        .filter(Course.semester_id.in_(relevant_ids), Course.user_id == current_user.id)
        .all()
    )
    tasks = (
        db.query(Task)
        .filter(Task.semester_id.in_(relevant_ids), Task.user_id == current_user.id)
        .all()
    )

    # 4. Expand into concrete dates and filter to display range
    events: list[dict] = []

    for s in sessions:
        for week_num, d in dates_in_range(
            semester.start_date if s.course.semester_id == semester.id
            else (prev_sem.start_date if prev_sem and s.course.semester_id == prev_sem.id else next_sem.start_date),
            s.weeks,
            s.day_of_week,
            actual_start,
            actual_end,
        ):
            # Resolve clock time from period_schedule
            st, et = _resolve_event_time(s.course.semester, s.period_start, s.period_end, None, None)
            events.append({
                "type": "session",
                "id": s.id, "course_id": s.course_id,
                "course_name": s.course.name,
                "teacher": s.course.teacher,
                "course_type": s.course.course_type,
                "color": s.course.color,
                "day_of_week": s.day_of_week,
                "period_start": s.period_start, "period_end": s.period_end,
                "classroom": s.classroom,
                "date": d.isoformat(), "week_number": week_num,
                "start_time": st, "end_time": et,
                "source_semester_id": s.course.semester_id,
            })

    for t in tasks:
        if t.week_number is not None and t.day_of_week is not None:
            sem_start = semester.start_date
            for sem_id, sem in [(prev_sem.id, prev_sem) if prev_sem else (None, None),
                                 (semester.id, semester),
                                 (next_sem.id, next_sem) if next_sem else (None, None)]:
                if sem and sem_id == t.semester_id:
                    sem_start = sem.start_date
                    break
            d = semester.start_date if t.semester_id == semester.id else (
                prev_sem.start_date if prev_sem and t.semester_id == prev_sem.id
                else next_sem.start_date if next_sem else semester.start_date
            )
            # Compute the actual date from the semester start
            from app.utils.date_utils import session_date
            task_date = session_date(d, t.week_number, t.day_of_week)
            if actual_start <= task_date <= actual_end:
                st, et = _resolve_event_time(semester, t.period_start, t.period_end, t.start_time, t.end_time)
                events.append({
                    "type": "task",
                    "id": t.id, "title": t.title, "task_type": t.task_type,
                    "course_id": t.course_id,
                    "course_name": t.course.name if t.course else None,
                    "color": t.course.color if t.course else None,
                    "day_of_week": t.day_of_week,
                    "period_start": t.period_start, "period_end": t.period_end,
                    "classroom": t.classroom,
                    "date": task_date.isoformat(), "week_number": t.week_number,
                    "start_time": st, "end_time": et,
                    "source_semester_id": t.semester_id,
                })

    return {
        "primary_semester_id": semester.id,
        "primary_semester_name": semester.name,
        "prev_semester_id": prev_sem.id if prev_sem else None,
        "prev_semester_name": prev_sem.name if prev_sem else None,
        "next_semester_id": next_sem.id if next_sem else None,
        "next_semester_name": next_sem.name if next_sem else None,
        "display_start": actual_start.isoformat(),
        "display_end": actual_end.isoformat(),
        "events": events,
    }


# ── Internal helpers ───────────────────────────
def _get_owned_semester(db: Session, semester_id: int, user_id: int) -> Semester:
    """Fetch a semester by ID, ensuring it belongs to the current user."""
    semester = db.query(Semester).filter(
        Semester.id == semester_id, Semester.user_id == user_id
    ).first()
    if not semester:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Semester not found")
    return semester


def _deactivate_all(db: Session, user_id: int, exclude_id: int | None = None) -> None:
    """Set is_active=False for all semesters of a user."""
    query = db.query(Semester).filter(
        Semester.user_id == user_id, Semester.is_active == True
    )
    if exclude_id is not None:
        query = query.filter(Semester.id != exclude_id)
    query.update({"is_active": False}, synchronize_session=False)
