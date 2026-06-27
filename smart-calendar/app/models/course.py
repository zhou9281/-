"""
课程模型 — 对应数据库 courses 表
只存储课程的基本信息（名称、教师、类型），不存储时间地点。
时间地点拆分到 course_sessions 表（理论课）和 tasks 表（实验/研讨/考试）。
"""
from datetime import datetime, timezone
from sqlalchemy import String, DateTime, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.database import Base


class Course(Base):
    __tablename__ = "courses"

    # ── 基本信息 ──────────────────────────────────
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(
        String(200), nullable=False, comment="课程名称，例如 '高等数学'"
    )
    teacher: Mapped[str | None] = mapped_column(
        String(100), nullable=True, comment="任课教师"
    )
    course_type: Mapped[str] = mapped_column(
        String(50), default="必修课",
        comment="课程类型：必修课 / 选修课 / 体育课 等"
    )
    color: Mapped[str | None] = mapped_column(
        String(7), nullable=True,
        comment="课表显示颜色（十六进制），例如 '#4F46E5'"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )

    # ── 外键 ──────────────────────────────────────
    semester_id: Mapped[int] = mapped_column(
        ForeignKey("semesters.id", ondelete="CASCADE"), nullable=False
    )
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False
    )

    # ── 关联关系 ──────────────────────────────────
    semester = relationship("Semester", back_populates="courses")
    user = relationship("User", back_populates="courses")
    # 一个课程可以有多个理论课时间块
    sessions = relationship(
        "CourseSession", back_populates="course",
        cascade="all, delete-orphan", lazy="selectin"
    )
    # 一个课程可以有多个关联任务（实验/研讨/考试）
    tasks = relationship(
        "Task", back_populates="course",
        cascade="all, delete-orphan", lazy="selectin"
    )

    def __repr__(self):
        return f"<Course(id={self.id}, name='{self.name}', teacher='{self.teacher}')>"
