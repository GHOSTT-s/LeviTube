"""Local TTS narration generation and audio preview endpoints."""

from pathlib import Path
from fastapi import APIRouter, HTTPException, status
from fastapi.responses import FileResponse

from app.models import NarrationRequest, NarrationResponse, VoiceOption
from app.modules import narration_engine, project_manager, script_review

router = APIRouter(prefix="/api", tags=["narration"])


@router.get("/narration/voices", response_model=list[VoiceOption])
def list_voices() -> list[VoiceOption]:
    return narration_engine.list_available_voices()


@router.get("/projects/{project_id}/narration", response_model=NarrationResponse | None)
def get_project_narration(project_id: str) -> NarrationResponse | None:
    if not project_manager.get_project(project_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    return narration_engine.get_narration(project_id)


@router.post(
    "/projects/{project_id}/narration/generate",
    response_model=NarrationResponse,
    status_code=status.HTTP_201_CREATED,
)
def generate_project_narration(
    project_id: str, payload: NarrationRequest
) -> NarrationResponse:
    if not project_manager.get_project(project_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    try:
        return narration_engine.generate_narration(project_id, payload)
    except script_review.ApprovalRequiredError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except narration_engine.NarrationError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/projects/{project_id}/narration/audio")
def stream_project_narration(project_id: str) -> FileResponse:
    narration = narration_engine.get_narration(project_id)
    if not narration or not Path(narration.audio_path).is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Narration audio not found")
    return FileResponse(
        path=narration.audio_path,
        media_type="audio/wav",
        filename=f"{project_id}_narration.wav",
    )
