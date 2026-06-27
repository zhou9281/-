"""
课程时间块模型 — 对应数据库 course_sessions 表
一门理论课的固定重复时间。同一门课可以有多个 session（例如周一和周四教室不同）。
"""
from datetime import datetime, timezone
from sqlalchemy import String, Integer, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.database import Base


class CourseSession(Base):
    __tablename__ = "course_sessions"

    # ── 字段定义 ──────────────────────────────────
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    day_of_week: Mapped[int] = mapped_column(
        Integer, nullable=False, comment="星期几（1=周一, 7=周日）"
    )
    period_start: Mapped[int] = mapped_column(
        Integer, nullable=False, comment="开始节次（1-11）"
    )
    period_end: Mapped[int] = mapped_column(
        Integer, nullable=False, comment="结束节次（1-11）"
    )
    classroom: Mapped[str | None] = mapped_column(
        String(100), nullable=True, comment="上课教室，例如 '教301'"
    )
    weeks: Mapped[str] = mapped_column(
        String(100), nullable=False,
        comment="上课周次。连续周 '1-16'，单双周 '1,3,5,7,9,11,13,15'"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )

    # ── 外键 ——————————————————————————————————————
    course_id: Mapped[int] = mapped_column(
        ForeignKey("courses.id", ondelete="CASCADE"), nullable=False
    )

    # ── 关联关系 ──────────────────────────────────
    course = relationship("Course", back_populates="sessions")

    def __repr__(self):
        return (
            f"<CourseSession(id={self.id}, course_id={self.course_id}, "
            f"周{self.day_of_week} 第{self.period_start}-{self.period_end}节 "
            f"'{self.classroom}' weeks={self.weeks})>"
        )
