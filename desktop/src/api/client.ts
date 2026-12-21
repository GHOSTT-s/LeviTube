import type {
  DashboardStats,
  HealthResponse,
  Project,
  ProjectCreateInput,
  SystemSpecs,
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
};
