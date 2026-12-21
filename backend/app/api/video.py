"""Video rendering, streaming preview, and caption export endpoints."""

from pathlib import Path
from typing import Literal

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import FileResponse

from app.models import RenderRequest, RenderResponse
from app.modules import project_manager, script_review, video_engine

router = APIRouter(prefix="/api/projects/{project_id}/video", tags=["video"])


@router.get("", response_model=RenderResponse | None)
def get_video_status(project_id: str) -> RenderResponse | None:
    if not project_manager.get_project(project_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    return video_engine.get_render_status(project_id)


@router.post("/render", response_model=RenderResponse, status_code=status.HTTP_201_CREATED)
def render_video(project_id: str, payload: RenderRequest) -> RenderResponse:
    if not project_manager.get_project(project_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    try:
        return video_engine.render_project_video(project_id, payload)
    except script_review.ApprovalRequiredError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except video_engine.VideoRenderError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(exc)
        ) from exc


@router.get("/stream")
def stream_video(project_id: str) -> FileResponse:
    render = video_engine.get_render_status(project_id)
    if not render or not Path(render.output_path).is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Rendered video not found")
    return FileResponse(
        path=render.output_path,
        media_type="video/mp4",
        filename=f"{project_id}.mp4",
    )


@router.get("/captions/{fmt}")
def download_captions(project_id: str, fmt: Literal["srt", "ass"]) -> FileResponse:
    project = project_manager.get_project(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    cap_path = Path(project.workspace_path) / "captions" / f"subtitles.{fmt}"
    if not cap_path.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Caption file not found")
    return FileResponse(
        path=str(cap_path),
        media_type="text/plain; charset=utf-8",
        filename=f"{project_id}_subtitles.{fmt}",
    )
