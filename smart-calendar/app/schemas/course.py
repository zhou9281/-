"""
Pydantic schemas for course import and management.
"""
from datetime import date
from pydantic import BaseModel, Field, field_validator


# ── Preview response (from parser) ─────────────
class ParsedSessionOut(BaseModel):
    course_name: str
    teacher: str | None
    day_of_week: int
    period_start: int
    period_end: int
    classroom: str | None
    weeks: str
    task_type: str | None = None


class CellConflictOut(BaseModel):
    day_of_week: int
    period_start: int
    period_end: int
    courses: list[ParsedSessionOut]


class CourseGroupOut(BaseModel):
    """A course name + its sessions, grouped for the preview response."""
    course_name: str
    teacher: str | None
    sessions: list[ParsedSessionOut]
    dedup_status: str = "new"  # "new" | "duplicate" | "partial_overlap"


class ImportPreviewResponse(BaseModel):
    detected_format: str
    weekday_columns_found: int
    period_rows_found: int
    total_parsed: int
    courses: list[CourseGroupOut]
    conflicts: list[CellConflictOut]
    errors: list[str]


# ── Save request ───────────────────────────────
class CourseTypeChoice(BaseModel):
    """User's choice for each course. Only course_name is required."""
    course_name: str
    course_type: str | None = None    # user picks; if None, import service uses "必修课"
    color: str | None = None          # auto-assigned by import service, user can override


class SaveRequest(BaseModel):
    semester_id: int
    conflict_resolutions: dict[str, str] = Field(
        default_factory=dict,
        description="Key: conflict index (as string), Value: 'keep_all' | 'keep_0' | 'keep_1' | ..."
    )
    dedup_resolutions: dict[str, str] = Field(
        default_factory=dict,
        description="Key: course_name, Value: 'merge' | 'replace' | 'skip'"
    )
    course_types: list[CourseTypeChoice] = Field(default_factory=list)
    courses: list[CourseGroupOut]


class SaveResponse(BaseModel):
    courses_created: int
    sessions_created: int
    courses_skipped: int
    conflicts_preserved: int
    tasks_created: int = 0


# ── CRUD: Session ──────────────────────────────
class SessionCreate(BaseModel):
    day_of_week: int = Field(..., ge=1, le=7)
    period_start: int = Field(..., ge=1, le=12)
    period_end: int = Field(..., ge=1, le=12)
    classroom: str | None = Field(None, max_length=100)
    weeks: str = Field(..., min_length=1, max_length=200)

    @property
    def is_valid_period(self) -> bool:
        return self.period_start <= self.period_end


class SessionUpdate(BaseModel):
    day_of_week: int | None = Field(None, ge=1, le=7)
    period_start: int | None = Field(None, ge=1, le=11)
    period_end: int | None = Field(None, ge=1, le=11)
    classroom: str | None = None
    weeks: str | None = None


class SessionOut(BaseModel):
    id: int
    course_id: int
    day_of_week: int
    period_start: int
    period_end: int
    classroom: str | None
    weeks: str

    model_config = {"from_attributes": True}


# ── CRUD: Task (linked to course) ──────────────
class TaskCreate(BaseModel):
    """Task creation — supports two forms:
    Form A (period-based): day_of_week, period_start, period_end, week_number
    Form B (clock-based):  scheduled_date, start_time, end_time
    Fields can be mixed; clock-based takes priority for display.
    """
    task_type: str = Field(..., min_length=1, max_length=50)
    day_of_week: int | None = Field(None, ge=1, le=7)
    period_start: int | None = Field(None, ge=1, le=12)
    period_end: int | None = Field(None, ge=1, le=12)
    classroom: str | None = Field(None, max_length=100)
    week_number: int | None = Field(None, ge=1, le=52)
    scheduled_date: date | None = None
    start_time: str | None = Field(None, pattern=r"^\d{2}:\d{2}$")
    end_time: str | None = Field(None, pattern=r"^\d{2}:\d{2}$")


class TaskOut(BaseModel):
    id: int
    title: str
    task_type: str
    course_id: int | None
    day_of_week: int | None
    period_start: int | None
    period_end: int | None
    classroom: str | None
    week_number: int | None
    scheduled_date: date | None = None
    start_time: str | None = None
    end_time: str | None = None
    status: str

    model_config = {"from_attributes": True}

    @field_validator("start_time", "end_time", mode="before")
    @classmethod
    def time_to_str(cls, v):
        if v is None:
            return None
        from datetime import time
        if isinstance(v, time):
            return v.strftime("%H:%M")
        return str(v)[:5]


# ── CRUD: Course ───────────────────────────────
class CourseCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    teacher: str | None = Field(None, max_length=100)
    course_type: str = "必修课"
    color: str | None = None
    semester_id: int
    sessions: list[SessionCreate] = Field(default_factory=list)


class CourseUpdate(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=200)
    teacher: str | None = None
    course_type: str | None = None
    color: str | None = None


class OverlapWarning(BaseModel):
    type: str
    with_course_name: str
    with_session_id: int
    day_of_week: int
    period_start: int
    period_end: int


class CourseDetail(BaseModel):
    id: int
    name: str
    teacher: str | None
    course_type: str
    color: str | None
    semester_id: int
    sessions: list[SessionOut]
    tasks: list[TaskOut]
    warnings: list[OverlapWarning] = []

    model_config = {"from_attributes": True}


class CourseListItem(BaseModel):
    id: int
    name: str
    teacher: str | None
    course_type: str
    color: str | None
    session_count: int
    task_count: int

    model_config = {"from_attributes": True}


class CourseListResponse(BaseModel):
    courses: list[CourseListItem]
