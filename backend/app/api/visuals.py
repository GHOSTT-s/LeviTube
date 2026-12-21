"""Open-license visual sourcing, preview streaming, and scene replacement endpoints."""

from fastapi import APIRouter, HTTPException, status
from fastapi.responses import FileResponse

from app.models import (
    MediaAssetResponse,
    SceneVisualReplaceRequest,
    VisualCollectionResponse,
    VisualSourceRequest,
)
from app.modules import project_manager, script_review, visual_engine

router = APIRouter(prefix="/api/projects/{project_id}/visuals", tags=["visuals"])


@router.get("", response_model=VisualCollectionResponse)
def list_visuals(project_id: str) -> VisualCollectionResponse:
    if not project_manager.get_project(project_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    return visual_engine.list_project_visuals(project_id)


@router.post("/source", response_model=VisualCollectionResponse, status_code=status.HTTP_201_CREATED)
def source_visuals(project_id: str, payload: VisualSourceRequest) -> VisualCollectionResponse:
    if not project_manager.get_project(project_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    try:
        return visual_engine.source_project_visuals(project_id, payload)
    except script_review.ApprovalRequiredError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/scenes/{scene_id}/replace", response_model=MediaAssetResponse)
def replace_scene_visual(
    project_id: str, scene_id: str, payload: SceneVisualReplaceRequest
) -> MediaAssetResponse:
    if not project_manager.get_project(project_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    try:
        return visual_engine.replace_scene_visual(project_id, scene_id, payload)
    except script_review.ApprovalRequiredError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/{media_id}/file")
def serve_visual_file(project_id: str, media_id: str) -> FileResponse:
    path = visual_engine.get_media_file_path(project_id, media_id)
    if not path:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Media file not found")
    media_type = "image/png" if path.suffix.lower() == ".png" else "image/jpeg"
    return FileResponse(path=str(path), media_type=media_type, filename=path.name)
