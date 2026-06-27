"""
Task model — course-linked labs/discussions/exams, standalone assignments, rescheduled sessions.
"""
from datetime import datetime, date, time, timezone
from sqlalchemy import String, Integer, Float, Date, Time, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.database import Base


class Task(Base):
    __tablename__ = "tasks"

    # ── Basic info ──────────────────────────────
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    task_type: Mapped[str] = mapped_column(
        String(50), default="other",
        comment="User-defined type: e.g. 实验, 研讨, 考试, 答疑, ..."
    )

    # ── Period-based timing (Form A) ────────────
    day_of_week: Mapped[int | None] = mapped_column(Integer, nullable=True)
    period_start: Mapped[int | None] = mapped_column(Integer, nullable=True)
    period_end: Mapped[int | None] = mapped_column(Integer, nullable=True)
    classroom: Mapped[str | None] = mapped_column(String(100), nullable=True)
    week_number: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # ── Clock-based timing (Form B) ─────────────
    scheduled_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    start_time: Mapped[time | None] = mapped_column(Time, nullable=True)
    end_time: Mapped[time | None] = mapped_column(Time, nullable=True)

    # ── Floating tasks ───────────────────────────
    deadline: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    estimated_hours: Mapped[float | None] = mapped_column(Float, nullable=True)

    # ── Status ───────────────────────────────────
    priority: Mapped[int | None] = mapped_column(Integer, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="pending")

    # ── Timestamps ───────────────────────────────
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    # ── Foreign keys ─────────────────────────────
    course_id: Mapped[int | None] = mapped_column(ForeignKey("courses.id", ondelete="CASCADE"), nullable=True)
    semester_id: Mapped[int] = mapped_column(ForeignKey("semesters.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)

    # ── Relationships ────────────────────────────
    course = relationship("Course", back_populates="tasks")
    semester = relationship("Semester", back_populates="tasks")
    user = relationship("User", back_populates="tasks")

    def __repr__(self):
        return f"<Task(id={self.id}, title='{self.title}', type={self.task_type})>"
