"""LeviTube FastAPI entry point."""

from contextlib import asynccontextmanager
import logging
from typing import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.health import router as health_router
from app.api.narration import router as narration_router
from app.api.projects import router as projects_router
from app.api.research import router as research_router
from app.api.scripts import router as scripts_router
from app.api.video import router as video_router
from app.api.visuals import router as visuals_router
from app.config import settings
from app.database import init_db
from app.logging_config import configure_logging

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    configure_logging(settings.log_level)
    settings.ensure_directories()
    db_path = init_db()
    logger.info("LeviTube backend initialized (db=%s)", db_path)
    yield
    logger.info("LeviTube backend shutting down")


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "null",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health_router)
app.include_router(projects_router)
app.include_router(research_router)
app.include_router(scripts_router)
app.include_router(narration_router)
app.include_router(visuals_router)
app.include_router(video_router)


def run() -> None:
    import uvicorn

    uvicorn.run("app.main:app", host=settings.host, port=settings.port, reload=False)


if __name__ == "__main__":
    run()
