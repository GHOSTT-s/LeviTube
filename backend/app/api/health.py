"""Health check and system specification endpoints."""

from datetime import datetime, timezone

from fastapi import APIRouter
import psutil

from app.config import settings
from app.database import get_connection
from app.models import HealthResponse, SystemSpecsResponse
from app.modules.system_info import detect_ffmpeg, detect_ollama, get_system_specs

router = APIRouter(prefix="/api", tags=["system"])


@router.get("/health", response_model=HealthResponse)
def health_check() -> HealthResponse:
    db_ok = False
    try:
        with get_connection() as conn:
            conn.execute("SELECT 1").fetchone()
        db_ok = True
    except Exception:
        db_ok = False

    ffmpeg_ok, _ = detect_ffmpeg()
    ollama_ok, _ = detect_ollama()
    settings.ensure_directories()
    disk_free_gb = round(psutil.disk_usage(str(settings.projects_dir)).free / (1024**3), 2)

    return HealthResponse(
        status="ok" if db_ok else "degraded",
        app=settings.app_name,
        version=settings.app_version,
        database_ok=db_ok,
        ffmpeg_available=ffmpeg_ok,
        ollama_available=ollama_ok,
        disk_free_gb=disk_free_gb,
        timestamp=datetime.now(timezone.utc).isoformat(),
    )


@router.get("/system/specs", response_model=SystemSpecsResponse)
def system_specs() -> SystemSpecsResponse:
    return get_system_specs()
