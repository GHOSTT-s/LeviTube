import type {
  CaptionStyle,
  DashboardStats,
  HealthResponse,
  MediaAsset,
  NarrationData,
  OllamaStatus,
  ProductionReadiness,
  Project,
  ProjectCreateInput,
  RenderData,
  ResearchBrief,
  ResearchProvider,
  ScriptApprovalResponse,
  ScriptSection,
  ScriptVersion,
  SystemSpecs,
  TTSEngine,
  VisualCollection,
  VisualProvider,
  VoiceOption,
} from "../types";

const STORAGE_KEY = "levitube_backend_url";
const DEFAULT_ELECTRON_BACKEND_URL = "http://127.0.0.1:8765";

export function getBackendUrl(): string {
  const saved = window.localStorage.getItem(STORAGE_KEY);
  if (saved !== null) {
    return saved.replace(/\/+$/, "");
  }
  const isElectron = Boolean(window.levitube) || window.location.protocol === "file:";
  return isElectron ? DEFAULT_ELECTRON_BACKEND_URL : "";
}

export function setBackendUrl(url: string): string {
  const normalized = url.trim().replace(/\/+$/, "");
  window.localStorage.setItem(STORAGE_KEY, normalized);
  return normalized;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const url = `${getBackendUrl()}${path}`;
  let response: Response;
  try {
    response = await fetch(url, {
      ...init,
      headers: {
        "Content-Type": "application/json",
        ...(init?.headers || {}),
      },
    });
  } catch {
    throw new Error(
      `Cannot reach LeviTube backend at ${getBackendUrl()}. Make sure the Python FastAPI server is running.`
    );
  }

  if (!response.ok) {
    let detail = `${response.status} ${response.statusText}`;
    try {
      const body = await response.json();
      if (body?.detail) {
        detail = typeof body.detail === "string" ? body.detail : JSON.stringify(body.detail);
      }
    } catch {
      // ignore non-JSON error bodies
    }
    throw new Error(detail);
  }

  if (response.status === 204) {
    return undefined as T;
  }
  return (await response.json()) as T;
}

export const api = {
  getHealth: (): Promise<HealthResponse> => request<HealthResponse>("/api/health"),
  getSystemSpecs: (): Promise<SystemSpecs> => request<SystemSpecs>("/api/system/specs"),
  getStats: (): Promise<DashboardStats> => request<DashboardStats>("/api/projects/stats"),
  listProjects: (): Promise<Project[]> => request<Project[]>("/api/projects"),
  getProject: (id: string): Promise<Project> => request<Project>(`/api/projects/${id}`),
  createProject: (payload: ProjectCreateInput): Promise<Project> =>
    request<Project>("/api/projects", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  deleteProject: (id: string): Promise<void> =>
    request<void>(`/api/projects/${id}`, { method: "DELETE" }),

  // Phase 2: Research & AI
  runResearch: (
    projectId: string,
    providers: ResearchProvider[],
    maxSources = 6
  ): Promise<ResearchBrief> =>
    request<ResearchBrief>(`/api/projects/${projectId}/research`, {
      method: "POST",
      body: JSON.stringify({ providers, max_sources: maxSources }),
    }),
  getResearch: (projectId: string): Promise<ResearchBrief | null> =>
    request<ResearchBrief | null>(`/api/projects/${projectId}/research`),
  deleteSource: (projectId: string, sourceId: string): Promise<void> =>
    request<void>(`/api/projects/${projectId}/sources/${sourceId}`, { method: "DELETE" }),
  getOllamaStatus: (): Promise<OllamaStatus> => request<OllamaStatus>("/api/ai/status"),
  generateScript: (
    projectId: string,
    model?: string,
    extraInstructions = ""
  ): Promise<ScriptVersion> =>
    request<ScriptVersion>(`/api/projects/${projectId}/scripts/generate`, {
      method: "POST",
      body: JSON.stringify({
        model: model || null,
        extra_instructions: extraInstructions,
      }),
    }),
  getLatestScript: (projectId: string): Promise<ScriptVersion | null> =>
    request<ScriptVersion | null>(`/api/projects/${projectId}/scripts/latest`),

  // Phase 3: Script Review & Approval
  updateScript: (
    projectId: string,
    scriptId: string,
    title: string,
    sections: ScriptSection[]
  ): Promise<ScriptVersion> =>
    request<ScriptVersion>(`/api/projects/${projectId}/scripts/${scriptId}`, {
      method: "PUT",
      body: JSON.stringify({ title, sections }),
    }),
  regenerateSection: (
    projectId: string,
    scriptId: string,
    sectionId: string,
    model?: string,
    instructions = ""
  ): Promise<ScriptVersion> =>
    request<ScriptVersion>(
      `/api/projects/${projectId}/scripts/${scriptId}/sections/${sectionId}/regenerate`,
      {
        method: "POST",
        body: JSON.stringify({ model: model || null, instructions }),
      }
    ),
  approveScript: (projectId: string, scriptId: string): Promise<ScriptApprovalResponse> =>
    request<ScriptApprovalResponse>(
      `/api/projects/${projectId}/scripts/${scriptId}/approve`,
      { method: "POST" }
    ),
  rejectScript: (projectId: string, scriptId: string): Promise<ScriptApprovalResponse> =>
    request<ScriptApprovalResponse>(
      `/api/projects/${projectId}/scripts/${scriptId}/reject`,
      { method: "POST" }
    ),
  getProductionReadiness: (projectId: string): Promise<ProductionReadiness> =>
    request<ProductionReadiness>(`/api/projects/${projectId}/production/readiness`),

  // Phase 4: Narration
  listVoices: (): Promise<VoiceOption[]> => request<VoiceOption[]>("/api/narration/voices"),
  getNarration: (projectId: string): Promise<NarrationData | null> =>
    request<NarrationData | null>(`/api/projects/${projectId}/narration`),
  generateNarration: (
    projectId: string,
    payload: { voice_id: string; engine: TTSEngine; speed: number; volume: number }
  ): Promise<NarrationData> =>
    request<NarrationData>(`/api/projects/${projectId}/narration/generate`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // Phase 5: Visuals
  listVisuals: (projectId: string): Promise<VisualCollection> =>
    request<VisualCollection>(`/api/projects/${projectId}/visuals`),
  sourceVisuals: (
    projectId: string,
    providers: VisualProvider[],
    fallbackToGraphic = true
  ): Promise<VisualCollection> =>
    request<VisualCollection>(`/api/projects/${projectId}/visuals/source`, {
      method: "POST",
      body: JSON.stringify({ providers, fallback_to_graphic: fallbackToGraphic }),
    }),
  replaceSceneVisual: (
    projectId: string,
    sceneId: string,
    payload: { query: string; providers: VisualProvider[]; force_graphic: boolean }
  ): Promise<MediaAsset> =>
    request<MediaAsset>(`/api/projects/${projectId}/visuals/scenes/${sceneId}/replace`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // Phase 6: Video Production
  getRenderStatus: (projectId: string): Promise<RenderData | null> =>
    request<RenderData | null>(`/api/projects/${projectId}/video`),
  renderVideo: (
    projectId: string,
    payload: {
      caption_style: CaptionStyle;
      fps: number;
      preview_mode: boolean;
      bg_music_path: string;
      bg_music_volume: number;
    }
  ): Promise<RenderData> =>
    request<RenderData>(`/api/projects/${projectId}/video/render`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
};
