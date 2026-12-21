"""Local Ollama AI status and script generation endpoints."""

from fastapi import APIRouter, HTTPException, status

from app.models import (
    OllamaStatusResponse,
    ProductionReadinessResponse,
    ScriptApprovalResponse,
    ScriptGenerateRequest,
    ScriptUpdateRequest,
    ScriptVersionResponse,
    SectionRegenerateRequest,
)
from app.modules import ai_engine, project_manager, script_generator, script_review

router = APIRouter(prefix="/api", tags=["ai-scripts"])


@router.get("/ai/status", response_model=OllamaStatusResponse)
def ollama_status() -> OllamaStatusResponse:
    return ai_engine.get_ollama_status()


@router.post(
    "/projects/{project_id}/scripts/generate",
    response_model=ScriptVersionResponse,
    status_code=status.HTTP_201_CREATED,
)
def generate_project_script(
    project_id: str, payload: ScriptGenerateRequest
) -> ScriptVersionResponse:
    if not project_manager.get_project(project_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    try:
        return script_generator.generate_script(
            project_id=project_id,
            model=payload.model,
            extra_instructions=payload.extra_instructions,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except ai_engine.AIEngineError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc


@router.get(
    "/projects/{project_id}/scripts",
    response_model=list[ScriptVersionResponse],
)
def list_project_scripts(project_id: str) -> list[ScriptVersionResponse]:
    if not project_manager.get_project(project_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    return script_generator.list_scripts(project_id)


@router.get(
    "/projects/{project_id}/scripts/latest",
    response_model=ScriptVersionResponse | None,
)
def get_latest_project_script(project_id: str) -> ScriptVersionResponse | None:
    if not project_manager.get_project(project_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    return script_generator.get_latest_script(project_id)


@router.put(
    "/projects/{project_id}/scripts/{script_id}",
    response_model=ScriptVersionResponse,
)
def edit_project_script(
    project_id: str, script_id: str, payload: ScriptUpdateRequest
) -> ScriptVersionResponse:
    try:
        return script_review.update_script(project_id, script_id, payload)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post(
    "/projects/{project_id}/scripts/{script_id}/sections/{section_id}/regenerate",
    response_model=ScriptVersionResponse,
)
def regenerate_script_section(
    project_id: str,
    script_id: str,
    section_id: str,
    payload: SectionRegenerateRequest,
) -> ScriptVersionResponse:
    try:
        return script_review.regenerate_section(
            project_id=project_id,
            script_id=script_id,
            section_id=section_id,
            model=payload.model,
            instructions=payload.instructions,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ai_engine.AIEngineError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)
        ) from exc


@router.post(
    "/projects/{project_id}/scripts/{script_id}/approve",
    response_model=ScriptApprovalResponse,
)
def approve_project_script(project_id: str, script_id: str) -> ScriptApprovalResponse:
    try:
        return script_review.approve_script(project_id, script_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post(
    "/projects/{project_id}/scripts/{script_id}/reject",
    response_model=ScriptApprovalResponse,
)
def reject_project_script(project_id: str, script_id: str) -> ScriptApprovalResponse:
    try:
        return script_review.reject_script(project_id, script_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get(
    "/projects/{project_id}/production/readiness",
    response_model=ProductionReadinessResponse,
)
def get_production_readiness(project_id: str) -> ProductionReadinessResponse:
    try:
        return script_review.check_production_readiness(project_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
