"""
Semester model — one user can have many semesters.
Each semester has independent courses and tasks.
"""
from datetime import datetime, date, timezone, timedelta
from sqlalchemy import String, Integer, Boolean, Date, DateTime, ForeignKey
from sqlalchemy.dialects.postgresql import JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.database import Base
from app.core.config import settings


class Semester(Base):
    __tablename__ = "semesters"

    # ── Fields ─────────────────────────────────
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(
        String(100), nullable=False, comment="e.g. '2024-2025 Semester 1'"
    )
    semester_type: Mapped[str] = mapped_column(
        String(20), default="semester", nullable=False,
        comment="semester | break"
    )
    start_date: Mapped[date] = mapped_column(
        Date, nullable=False, comment="First day of the semester"
    )
    total_weeks: Mapped[int] = mapped_column(
        Integer, default=18, comment="Number of weeks (default 18)"
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=False, comment="Currently active semester"
    )
    display_time_range: Mapped[dict] = mapped_column(
        JSON, nullable=False,
        default=lambda: settings.DEFAULT_DISPLAY_TIME_RANGE,
        comment='{"start":"08:00","end":"24:00"} — visible time window per day'
    )
    period_schedule: Mapped[dict] = mapped_column(
        JSON, nullable=False,
        default=lambda: settings.DEFAULT_PERIOD_SCHEDULE,
        comment='{"1":["08:00","08:50"],...} — period number → [start, end] times'
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )

    # ── Foreign key ────────────────────────────
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )

    # ── Relationships ──────────────────────────
    user = relationship("User", back_populates="semesters")
    courses = relationship("Course", back_populates="semester", lazy="selectin")
    tasks = relationship("Task", back_populates="semester", lazy="selectin")

    # ── Computed properties ────────────────────
    @property
    def end_date(self) -> date:
        """Last day (Sunday) of the final week."""
        from app.utils.date_utils import semester_end_date
        return semester_end_date(self.start_date, self.total_weeks)

    @property
    def current_week(self) -> int:
        """Which week we are in right now, clamped to [1, total_weeks]."""
        today = date.today()
        delta_days = (today - self.start_date).days
        if delta_days < 0:
            return 1
        week = (delta_days // 7) + 1
        return min(week, self.total_weeks)

    def __repr__(self):
        return f"<Semester(id={self.id}, name='{self.name}', type={self.semester_type}, active={self.is_active})>"
