"""
Pydantic schemas for Semester API requests and responses.
"""
from datetime import date, datetime
from pydantic import BaseModel, Field, model_validator


# ── Request models ─────────────────────────────
class SemesterCreate(BaseModel):
    """Payload for POST /semesters."""
    name: str = Field(..., min_length=1, max_length=100, description="e.g. '2024-2025 Semester 1'")
    semester_type: str = Field("semester", pattern="^(semester|break)$")
    start_date: date
    total_weeks: int = Field(18, ge=1, le=52, description="Total weeks (1-52)")
    is_active: bool = Field(False)
    display_time_range: dict | None = None   # auto-filled if omitted
    period_schedule: dict | None = None       # auto-filled if omitted

    @model_validator(mode="after")
    def name_must_not_be_empty(self):
        if not self.name.strip():
            raise ValueError("name must not be empty or whitespace-only")
        return self


class SemesterUpdate(BaseModel):
    """Payload for PATCH /semesters/{id}. All fields optional."""
    name: str | None = Field(None, min_length=1, max_length=100)
    semester_type: str | None = Field(None, pattern="^(semester|break)$")
    start_date: date | None = None
    total_weeks: int | None = Field(None, ge=1, le=52)
    is_active: bool | None = None
    display_time_range: dict | None = None
    period_schedule: dict | None = None


# ── Response models ────────────────────────────
class SemesterResponse(BaseModel):
    """Returned for single-semester responses."""
    id: int
    name: str
    semester_type: str
    start_date: date
    end_date: date
    total_weeks: int
    is_active: bool
    current_week: int
    display_time_range: dict | None = None
    period_schedule: dict | None = None
    was_trimmed: bool = False
    trimmed_message: str | None = None
    period_schedule: dict | None = None
    course_count: int = 0
    task_count: int = 0
    created_at: datetime

    model_config = {"from_attributes": True}


class SemesterListResponse(BaseModel):
    """Returned for GET /semesters."""
    semesters: list[SemesterResponse]


class SemesterActivateResponse(BaseModel):
    """Returned after activating a semester."""
    activated: SemesterResponse
    deactivated: int | None = None  # ID of previously active semester, if any
