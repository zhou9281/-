"""
导入所有模型 — SQLAlchemy 需要每个模型被 import 才能发现它们。
新增模型时，在这里加一行 import。
"""
from app.models.user import User
from app.models.semester import Semester
from app.models.course import Course
from app.models.course_session import CourseSession
from app.models.task import Task

# Base 和 get_db 从 database 模块导出，方便其他地方统一引用
from app.models.database import Base, get_db

__all__ = ["Base", "get_db", "User", "Semester", "Course", "CourseSession", "Task"]
