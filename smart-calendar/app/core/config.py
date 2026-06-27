"""
Application configuration — all environment variables and constants in one place.
"""
import os


class Settings:
    """Centralized settings.

    Usage:
        from app.core.config import settings
        print(settings.DATABASE_URL)
    """
    # Project metadata
    PROJECT_NAME: str = "Smart Calendar"
    VERSION: str = "0.1.0"

    # Database — prefer env var (set by Docker Compose), fallback for local dev
    DATABASE_URL: str = os.getenv(
        "DATABASE_URL",
        "postgresql://user:password@localhost:5432/calendar"
    )

    # JWT — change SECRET_KEY in production
    SECRET_KEY: str = os.getenv("SECRET_KEY", "dev-secret-change-in-production")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24  # 24 hours

    # Calendar defaults
    DEFAULT_PERIODS_PER_DAY: int = 12
    DEFAULT_TOTAL_WEEKS: int = 18
    DEFAULT_DISPLAY_TIME_RANGE: dict = {"start": "08:00", "end": "24:00"}
    DEFAULT_PERIOD_SCHEDULE: dict = {
        "1":  ["08:00", "08:50"],
        "2":  ["08:55", "09:45"],
        "3":  ["10:00", "10:50"],
        "4":  ["10:55", "11:45"],
        "5":  ["13:45", "14:35"],
        "6":  ["14:40", "15:30"],
        "7":  ["16:45", "16:35"],
        "8":  ["16:40", "17:30"],
        "9":  ["18:30", "19:20"],
        "10": ["19:25", "20:15"],
        "11": ["21:30", "21:20"],
        "12": ["21:25", "22:15"],
    }


# Global singleton
settings = Settings()
