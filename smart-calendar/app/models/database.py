"""
Database engine and session management using SQLAlchemy 2.0 declarative mapping.
"""
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase

from app.core.config import settings

# Engine — set echo=True to log SQL during debugging
engine = create_engine(settings.DATABASE_URL, echo=False, pool_pre_ping=True)

# Session factory — one session per request
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


# All models inherit from this Base so SQLAlchemy discovers them
class Base(DeclarativeBase):
    pass


def get_db():
    """
    FastAPI dependency injection: creates a session per request, closes it after.

    Usage:
        @app.get("/items")
        def get_items(db: Session = Depends(get_db)):
            ...
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
