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


ResearchProvider = Literal["wikipedia", "duckduckgo"]
ReliabilityStatus = Literal["verified", "unverified", "low_reliability", "unavailable"]


class ResearchRequest(BaseModel):
    providers: list[ResearchProvider] = Field(default_factory=lambda: ["wikipedia", "duckduckgo"])
    max_sources: int = Field(default=6, ge=1, le=15)


class ResearchSourceResponse(BaseModel):
    id: str
    project_id: str
    url: str
    title: str
    publisher: str
    published_at: str
    summary: str
    raw_excerpt: str
    attribution: str
    license_info: str
    reliability_status: ReliabilityStatus
    created_at: str


class KeyFact(BaseModel):
    fact: str
    source_id: str
    source_title: str


class ResearchBriefResponse(BaseModel):
    project_id: str
    topic: str
    providers_used: list[str]
    summary: str
    key_facts: list[KeyFact]
    sources: list[ResearchSourceResponse]
    warnings: list[str]
    generated_at: str


class OllamaStatusResponse(BaseModel):
    available: bool
    base_url: str
    models: list[str]
    recommended_model: str | None = None
    error: str | None = None


ScriptSectionKind = Literal["hook", "intro", "section", "transition", "conclusion"]


class ScriptSection(BaseModel):
    id: str
    kind: ScriptSectionKind
    heading: str
    narration: str
    visual_description: str
    estimated_duration_sec: int = Field(ge=1)
    source_ids: list[str] = Field(default_factory=list)


class ScriptGenerateRequest(BaseModel):
    model: str | None = None
    extra_instructions: str = Field(default="", max_length=1000)


class ScriptVersionResponse(BaseModel):
    id: str
    project_id: str
    version_number: int
    title: str
    sections: list[ScriptSection]
    full_text: str
    model_used: str
    is_approved: bool
    approved_at: str | None = None
    created_at: str
    unverified_citations: list[str] = Field(default_factory=list)


class ScriptUpdateRequest(BaseModel):
    title: str = Field(..., min_length=2, max_length=240)
    sections: list[ScriptSection] = Field(..., min_length=1)


class SectionRegenerateRequest(BaseModel):
    model: str | None = None
    instructions: str = Field(default="", max_length=800)


class ScriptApprovalResponse(BaseModel):
    project_id: str
    script_id: str
    is_approved: bool
    approved_at: str | None = None
    project_status: ProjectStatus


class ProductionReadinessResponse(BaseModel):
    project_id: str
    ready_for_production: bool
    script_approved: bool
    approved_script_id: str | None = None
    reason: str


TTSEngine = Literal["auto", "kokoro", "piper", "windows_sapi", "espeak"]


class VoiceOption(BaseModel):
    id: str
    name: str
    engine: Literal["kokoro", "piper", "windows_sapi", "espeak"]
    language: str
    available: bool
    notes: str


class NarrationRequest(BaseModel):
    voice_id: str = Field(default="af_heart", min_length=1, max_length=120)
    engine: TTSEngine = "auto"
    speed: float = Field(default=1.0, ge=0.5, le=2.0)
    volume: float = Field(default=1.0, ge=0.2, le=2.0)


class SceneAudioClip(BaseModel):
    scene_index: int
    section_name: str
    audio_path: str
    duration_sec: float


class NarrationResponse(BaseModel):
    project_id: str
    voice_id: str
    engine_used: str
    speed: float
    volume: float
    audio_path: str
    audio_url: str
    duration_sec: float
    file_size_bytes: int
    clips: list[SceneAudioClip] = Field(default_factory=list)
    updated_at: str


VisualProvider = Literal["wikimedia", "openverse", "graphic"]


class VisualSourceRequest(BaseModel):
    providers: list[VisualProvider] = Field(default_factory=lambda: ["wikimedia", "openverse"])
    fallback_to_graphic: bool = True


class SceneVisualReplaceRequest(BaseModel):
    query: str = Field(default="", max_length=200)
    providers: list[VisualProvider] = Field(default_factory=lambda: ["wikimedia", "openverse"])
    force_graphic: bool = False


class MediaAssetResponse(BaseModel):
    id: str
    project_id: str
    scene_id: str | None
    scene_index: int | None = None
    scene_heading: str = ""
    source_provider: str
    source_url: str
    local_path: str
    preview_url: str
    media_type: Literal["image", "video", "audio", "graphic"]
    author: str
    license_name: str
    license_url: str
    attribution_text: str
    created_at: str


class VisualCollectionResponse(BaseModel):
    project_id: str
    assets: list[MediaAssetResponse]
    warnings: list[str] = Field(default_factory=list)
    attribution_file: str = ""


CaptionStyle = Literal["shorts_bold", "bold_clean", "standard", "none"]


class RenderRequest(BaseModel):
    caption_style: CaptionStyle = "bold_clean"
    fps: int = Field(default=30, ge=24, le=60)
    preview_mode: bool = False
    bg_music_path: str = Field(default="", max_length=500)
    bg_music_volume: float = Field(default=0.15, ge=0.0, le=0.6)


class VideoValidationInfo(BaseModel):
    valid: bool
    width: int
    height: int
    aspect_ratio: str
    duration_sec: float
    has_video: bool
    has_audio: bool
    file_size_bytes: int


class RenderResponse(BaseModel):
    project_id: str
    status: str
    preview_mode: bool
    resolution: str
    aspect_ratio: str
    fps: int
    caption_style: CaptionStyle
    output_path: str
    video_url: str
    srt_path: str
    ass_path: str
    validation: VideoValidationInfo
    updated_at: str
