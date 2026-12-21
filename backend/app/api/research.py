"""Research execution and source management endpoints."""

from fastapi import APIRouter, HTTPException, status

from app.models import ResearchBriefResponse, ResearchRequest, ResearchSourceResponse
from app.modules import project_manager, research_engine, source_manager

router = APIRouter(prefix="/api/projects/{project_id}", tags=["research"])


@router.post("/research", response_model=ResearchBriefResponse)
def run_project_research(project_id: str, payload: ResearchRequest) -> ResearchBriefResponse:
    if not project_manager.get_project(project_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    return research_engine.run_research(
        project_id=project_id,
        providers=payload.providers,
        max_sources=payload.max_sources,
    )


@router.get("/research", response_model=ResearchBriefResponse | None)
def get_project_research(project_id: str) -> ResearchBriefResponse | None:
    if not project_manager.get_project(project_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    return research_engine.get_research_brief(project_id)


@router.get("/sources", response_model=list[ResearchSourceResponse])
def list_project_sources(project_id: str) -> list[ResearchSourceResponse]:
    if not project_manager.get_project(project_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    return source_manager.list_sources(project_id)


@router.delete("/sources/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_project_source(project_id: str, source_id: str) -> None:
    if not project_manager.get_project(project_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    deleted = source_manager.delete_source(project_id, source_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Source not found")
