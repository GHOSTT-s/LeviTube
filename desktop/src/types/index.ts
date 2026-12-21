export type VideoFormat = "shorts" | "long_form";

export type ProjectStatus =
  | "draft"
  | "researching"
  | "researched"
  | "scripting"
  | "script_review"
  | "script_approved"
  | "producing"
  | "completed"
  | "failed";

export interface Project {
  id: string;
  topic: string;
  format: VideoFormat;
  target_duration_sec: number;
  language: string;
  narration_voice: string;
  visual_style: string;
  target_audience: string;
  status: ProjectStatus;
  script_approved: boolean;
  workspace_path: string;
  folders: string[];
  created_at: string;
  updated_at: string;
}

export interface ProjectCreateInput {
  topic: string;
  format: VideoFormat;
  target_duration_sec: number;
  language: string;
  narration_voice: string;
  visual_style: string;
  target_audience: string;
}

export interface DashboardStats {
  total_projects: number;
  completed_videos: number;
  draft_projects: number;
  in_progress_projects: number;
}

export interface HealthResponse {
  status: "ok" | "degraded";
  app: string;
  version: string;
  database_ok: boolean;
  ffmpeg_available: boolean;
  ollama_available: boolean;
  disk_free_gb: number;
  timestamp: string;
}

export interface ModelRecommendation {
  name: string;
  size_hint: string;
  min_ram_gb: number;
  reason: string;
}

export interface SystemSpecs {
  os: string;
  cpu_model: string;
  cpu_cores_logical: number;
  ram_total_gb: number;
  ram_available_gb: number;
  disk_total_gb: number;
  disk_free_gb: number;
  gpu_detected: string;
  dedicated_gpu: boolean;
  ffmpeg_available: boolean;
  ffmpeg_version: string;
  ollama_available: boolean;
  ollama_url: string;
  ollama_models: string[];
  recommended_models: ModelRecommendation[];
  warnings: string[];
}

export type ResearchProvider = "wikipedia" | "duckduckgo";
export type ReliabilityStatus = "verified" | "unverified" | "low_reliability" | "unavailable";

export interface ResearchSource {
  id: string;
  project_id: string;
  url: string;
  title: string;
  publisher: string;
  published_at: string;
  summary: string;
  raw_excerpt: string;
  attribution: string;
  license_info: string;
  reliability_status: ReliabilityStatus;
  created_at: string;
}

export interface KeyFact {
  fact: string;
  source_id: string;
  source_title: string;
}

export interface ResearchBrief {
  project_id: string;
  topic: string;
  providers_used: string[];
  summary: string;
  key_facts: KeyFact[];
  sources: ResearchSource[];
  warnings: string[];
  generated_at: string;
}

export interface OllamaStatus {
  available: boolean;
  base_url: string;
  models: string[];
  recommended_model: string | null;
  error: string | null;
}

export type ScriptSectionKind = "hook" | "intro" | "section" | "transition" | "conclusion";

export interface ScriptSection {
  id: string;
  kind: ScriptSectionKind;
  heading: string;
  narration: string;
  visual_description: string;
  estimated_duration_sec: number;
  source_ids: string[];
}

export interface ScriptVersion {
  id: string;
  project_id: string;
  version_number: number;
  title: string;
  sections: ScriptSection[];
  full_text: string;
  model_used: string;
  is_approved: boolean;
  approved_at: string | null;
  created_at: string;
  unverified_citations: string[];
}

export interface ScriptApprovalResponse {
  project_id: string;
  script_id: string;
  is_approved: boolean;
  approved_at: string | null;
  project_status: ProjectStatus;
}

export interface ProductionReadiness {
  project_id: string;
  ready_for_production: boolean;
  script_approved: boolean;
  approved_script_id: string | null;
  reason: string;
}

export type TTSEngine = "auto" | "kokoro" | "piper" | "windows_sapi" | "espeak";

export interface VoiceOption {
  id: string;
  name: string;
  engine: "kokoro" | "piper" | "windows_sapi" | "espeak";
  language: string;
  available: boolean;
  notes: string;
}

export interface SceneAudioClip {
  scene_index: number;
  section_name: string;
  audio_path: string;
  duration_sec: number;
}

export interface NarrationData {
  project_id: string;
  voice_id: string;
  engine_used: string;
  speed: number;
  volume: number;
  audio_path: string;
  audio_url: string;
  duration_sec: number;
  file_size_bytes: number;
  clips: SceneAudioClip[];
  updated_at: string;
}

export type VisualProvider = "wikimedia" | "openverse" | "graphic";

export interface MediaAsset {
  id: string;
  project_id: string;
  scene_id: string | null;
  scene_index: number | null;
  scene_heading: string;
  source_provider: string;
  source_url: string;
  local_path: string;
  preview_url: string;
  media_type: "image" | "video" | "audio" | "graphic";
  author: string;
  license_name: string;
  license_url: string;
  attribution_text: string;
  created_at: string;
}

export interface VisualCollection {
  project_id: string;
  assets: MediaAsset[];
  warnings: string[];
  attribution_file: string;
}

export type CaptionStyle = "shorts_bold" | "bold_clean" | "standard" | "none";

export interface VideoValidationInfo {
  valid: boolean;
  width: number;
  height: number;
  aspect_ratio: string;
  duration_sec: number;
  has_video: boolean;
  has_audio: boolean;
  file_size_bytes: number;
}

export interface RenderData {
  project_id: string;
  status: string;
  preview_mode: boolean;
  resolution: string;
  aspect_ratio: string;
  fps: number;
  caption_style: CaptionStyle;
  output_path: string;
  video_url: string;
  srt_path: string;
  ass_path: string;
  validation: VideoValidationInfo;
  updated_at: string;
}

declare global {
  interface Window {
    levitube?: {
      getConfig: () => Promise<{ platform: string; backendUrl: string; appVersion: string }>;
      openExternal: (url: string) => Promise<void>;
    };
  }
}
