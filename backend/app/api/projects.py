"""Project CRUD and dashboard stats endpoints."""

from fastapi import APIRouter, HTTPException, status

from app.models import DashboardStats, ProjectCreate, ProjectResponse, ProjectUpdate
from app.modules import project_manager

router = APIRouter(prefix="/api/projects", tags=["projects"])


@router.get("/stats", response_model=DashboardStats)
def get_stats() -> DashboardStats:
    return project_manager.get_dashboard_stats()


@router.get("", response_model=list[ProjectResponse])
def list_all_projects() -> list[ProjectResponse]:
    return project_manager.list_projects()


@router.post("", response_model=ProjectResponse, status_code=status.HTTP_201_CREATED)
def create_new_project(payload: ProjectCreate) -> ProjectResponse:
    return project_manager.create_project(payload)


@router.get("/{project_id}", response_model=ProjectResponse)
def read_project(project_id: str) -> ProjectResponse:
    project = project_manager.get_project(project_id)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    return project


@router.patch("/{project_id}", response_model=ProjectResponse)
def patch_project(project_id: str, payload: ProjectUpdate) -> ProjectResponse:
    project = project_manager.update_project(project_id, payload)
    if not project:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
    return project


@router.delete("/{project_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_project(project_id: str) -> None:
    deleted = project_manager.delete_project(project_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Project not found")
