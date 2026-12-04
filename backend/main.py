import logging
import os
import time
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from backend.api.auth import router as auth_router
from backend.api.students import router as student_router
from backend.api.subjects import router as subject_router
from backend.api.timetable import router as timetable_router
from backend.api.events import router as event_router
from backend.api.attendance import router as attendance_router
from backend.api.materials import router as materials_router
from backend.api.assistant import router as assistant_router
from backend.api import goal
from backend.api import dashboard
from backend.database import BASE_DIR, SessionLocal
from backend.rag import get_rag_paths
from backend.services.llm import get_llm_config
from fastapi.middleware.cors import CORSMiddleware

logging.basicConfig(
    level=os.getenv("CAMPUSPILOT_LOG_LEVEL", "INFO").upper(),
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
logger = logging.getLogger("campuspilot")

app = FastAPI(
    title="CampusPilot AI",
    description="Personal AI-powered student assistant",
    version="0.1.0"
)

_default_origins = "http://localhost:5173,http://127.0.0.1:5173"
allowed_origins = [
    origin.strip()
    for origin in os.getenv("CAMPUSPILOT_CORS_ORIGINS", _default_origins).split(",")
    if origin.strip() and origin.strip() != "*"
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "X-CSRF-Token"],
)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    start = time.monotonic()
    response = await call_next(request)
    elapsed_ms = round((time.monotonic() - start) * 1000, 1)
    if request.url.path.startswith(("/auth", "/students")):
        response.headers.setdefault("Cache-Control", "no-store")
    logger.info("%s %s -> %s (%.1fms)", request.method, request.url.path, response.status_code, elapsed_ms)
    return response
app.include_router(auth_router)
app.include_router(student_router)
app.include_router(subject_router)
app.include_router(timetable_router)
app.include_router(event_router)
app.include_router(attendance_router)
app.include_router(materials_router)
app.include_router(assistant_router)
app.include_router(goal.router)
app.include_router(dashboard.router)
FRONTEND_DIST_DIR = Path(
    os.getenv("CAMPUSPILOT_FRONTEND_DIST", str(BASE_DIR / "frontend" / "dist"))
).resolve()

_API_PREFIXES = ("auth", "students", "health", "docs", "redoc", "openapi.json")

if FRONTEND_DIST_DIR.is_dir():
    assets_dir = FRONTEND_DIST_DIR / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="frontend-assets")

    icons_dir = FRONTEND_DIST_DIR / "icons"
    if icons_dir.is_dir():
        app.mount("/icons", StaticFiles(directory=str(icons_dir)), name="frontend-icons")


@app.get("/health")
def health_check():
    db = SessionLocal()
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        logger.exception("Database health check failed")
        raise HTTPException(status_code=503, detail="Database unavailable")
    finally:
        db.close()

    _, index_path, chunks_path = get_rag_paths()
    llm_cfg = get_llm_config()
    return {
        "status": "healthy",
        "database": "ok",
        "rag_index_present": index_path.exists() and chunks_path.exists(),
        "llm_provider": llm_cfg["provider"],
        "llm_model": llm_cfg["model"],
    }


@app.get("/")
def home():
    if FRONTEND_DIST_DIR.is_dir():
        index_file = FRONTEND_DIST_DIR / "index.html"
        if index_file.is_file():
            return FileResponse(index_file)
    return {
        "project": "CampusPilot AI",
        "status": "running",
        "message": "Your personal student assistant backend is online."
    }


@app.get("/{full_path:path}")
def serve_spa(full_path: str):
    if not FRONTEND_DIST_DIR.is_dir():
        raise HTTPException(status_code=404, detail="Not found")

    first_segment = full_path.lstrip("/").split("/", 1)[0]
    if first_segment in _API_PREFIXES:
        raise HTTPException(status_code=404, detail="Not found")

    candidate = (FRONTEND_DIST_DIR / full_path.lstrip("/")).resolve()
    if candidate.is_file() and candidate.is_relative_to(FRONTEND_DIST_DIR):
        return FileResponse(candidate)

    index_file = FRONTEND_DIST_DIR / "index.html"
    if index_file.is_file():
        return FileResponse(index_file)
    raise HTTPException(status_code=404, detail="Not found")