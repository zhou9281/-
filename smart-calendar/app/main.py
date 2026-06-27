"""
Smart Calendar — FastAPI application entry point.
"""
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse

from app.models import Base
from app.models.database import engine
from app.api.auth import router as auth_router
from app.api.semesters import router as semesters_router
from app.api.courses import router as courses_router


# ── Application lifecycle ──────────────────────
@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup: create tables. Shutdown: release connections."""
    Base.metadata.create_all(bind=engine)
    print("✅ Database tables ready")
    yield
    engine.dispose()
    print("👋 Database connections released")


app = FastAPI(
    title="智能日程管家",
    version="0.1.0",
    lifespan=lifespan,
)

# Allow access from any origin (needed for phone access)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Register API routers ───────────────────────
app.include_router(auth_router)
app.include_router(semesters_router)
app.include_router(courses_router)

# ── Static files (JS, CSS) ─────────────────────
app.mount("/static", StaticFiles(directory="app/static"), name="static")


@app.get("/")
def read_root():
    return FileResponse("app/static/index.html")


@app.get("/health")
def health_check():
    return {"status": "ok"}
