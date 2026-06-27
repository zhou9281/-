"""
用户模型 — 对应数据库 users 表
"""
from datetime import datetime, timezone
from sqlalchemy import String, DateTime
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.database import Base


class User(Base):
    __tablename__ = "users"

    # ── 字段定义 ─────────────────────────────
    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(
        String(255), unique=True, nullable=False, index=True
    )
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
    )

    # ── 关联关系 ──────────────────────────────
    semesters = relationship("Semester", back_populates="user", lazy="selectin")
    courses = relationship("Course", back_populates="user", lazy="selectin")
    tasks = relationship("Task", back_populates="user", lazy="selectin")

    def __repr__(self):
        return f"<User(id={self.id}, email='{self.email}')>"
