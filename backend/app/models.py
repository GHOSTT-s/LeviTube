"""Pydantic schemas for LeviTube API requests and responses."""

from typing import Literal
from pydantic import BaseModel, Field


VideoFormat = Literal["shorts", "long_form"]
ProjectStatus = Literal[
    "draft",
    "researching",
    "researched",
    "scripting",
    "script_review",
    "script_approved",
    "producing",
    "completed",
    "failed",
]


class ProjectCreate(BaseModel):
    topic: str = Field(..., min_length=3, max_length=300)
    format: VideoFormat = "shorts"
    target_duration_sec: int = Field(default=60, ge=15, le=3600)
    language: str = Field(default="en", min_length=2, max_length=16)
    narration_voice: str = Field(default="af_heart", min_length=1, max_length=80)
    visual_style: str = Field(default="documentary", min_length=1, max_length=80)
    target_audience: str = Field(default="", max_length=200)


class ProjectUpdate(BaseModel):
    topic: str | None = Field(default=None, min_length=3, max_length=300)
    format: VideoFormat | None = None
    target_duration_sec: int | None = Field(default=None, ge=15, le=3600)
    language: str | None = Field(default=None, min_length=2, max_length=16)
    narration_voice: str | None = Field(default=None, min_length=1, max_length=80)
    visual_style: str | None = Field(default=None, min_length=1, max_length=80)
    target_audience: str | None = Field(default=None, max_length=200)


class ProjectResponse(BaseModel):
    id: str
    topic: str
    format: VideoFormat
    target_duration_sec: int
    language: str
    narration_voice: str
    visual_style: str
    target_audience: str
    status: ProjectStatus
    script_approved: bool
    workspace_path: str
    folders: list[str]
    created_at: str
    updated_at: str


class DashboardStats(BaseModel):
    total_projects: int
    completed_videos: int
    draft_projects: int
    in_progress_projects: int


class ModelRecommendation(BaseModel):
    name: str
    size_hint: str
    min_ram_gb: int
    reason: str


class SystemSpecsResponse(BaseModel):
    os: str
    cpu_model: str
    cpu_cores_logical: int
    ram_total_gb: float
    ram_available_gb: float
    disk_total_gb: float
    disk_free_gb: float
    gpu_detected: str
    dedicated_gpu: bool
    ffmpeg_available: bool
    ffmpeg_version: str
    ollama_available: bool
    ollama_url: str
    ollama_models: list[str]
    recommended_models: list[ModelRecommendation]
    warnings: list[str]


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    app: str
    version: str
    database_ok: bool
    ffmpeg_available: bool
    ollama_available: bool
    disk_free_gb: float
    timestamp: str
