import { useCallback, useEffect, useState } from "react";
import { LayoutDashboard, PlusCircle, Settings as SettingsIcon } from "lucide-react";
import { api } from "./api/client";
import { Dashboard } from "./pages/Dashboard";
import { NewProject } from "./pages/NewProject";
import { ProjectWorkspace } from "./pages/ProjectWorkspace";
import { Settings } from "./pages/Settings";
import type { DashboardStats, HealthResponse, Project, SystemSpecs } from "./types";

type View = "dashboard" | "new_project" | "workspace" | "settings";

export default function App() {
  const [view, setView] = useState<View>("dashboard");
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [specs, setSpecs] = useState<SystemSpecs | null>(null);
  const [stats, setStats] = useState<DashboardStats | null>(null);
  const [projects, setProjects] = useState<Project[]>([]);
  const [activeProject, setActiveProject] = useState<Project | null>(null);
  const [loading, setLoading] = useState(true);
  const [connectionError, setConnectionError] = useState<string | null>(null);

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [h, s, st, list] = await Promise.all([
        api.getHealth(),
        api.getSystemSpecs(),
        api.getStats(),
        api.listProjects(),
      ]);
      setHealth(h);
      setSpecs(s);
      setStats(st);
      setProjects(list);
      setConnectionError(null);
    } catch (err) {
      setHealth(null);
      setConnectionError(
        err instanceof Error ? err.message : "Failed to connect to LeviTube backend."
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand">
          <div className="brand-mark">LT</div>
          <div>
            <div className="brand-title">LeviTube</div>
            <div className="brand-sub">Local Video Studio</div>
          </div>
        </div>

        <nav className="nav">
          <button
            className={`nav-item ${view === "dashboard" || view === "workspace" ? "active" : ""}`}
            onClick={() => setView("dashboard")}
          >
            <LayoutDashboard size={17} />
            Dashboard
          </button>
          <button
            className={`nav-item ${view === "new_project" ? "active" : ""}`}
            onClick={() => setView("new_project")}
          >
            <PlusCircle size={17} />
            New Project
          </button>
          <button
            className={`nav-item ${view === "settings" ? "active" : ""}`}
            onClick={() => setView("settings")}
          >
            <SettingsIcon size={17} />
            Settings
          </button>
        </nav>

        <div className="status-card">
          <div className="status-row">
            <span className="muted">Backend</span>
            <span>
              <span className={`dot ${health?.status === "ok" ? "ok" : "error"}`} />{" "}
              {health ? "Online" : "Offline"}
            </span>
          </div>
          <div className="status-row">
            <span className="muted">FFmpeg</span>
            <span>
              <span className={`dot ${health?.ffmpeg_available ? "ok" : "warn"}`} />{" "}
              {health?.ffmpeg_available ? "Ready" : "Missing"}
            </span>
          </div>
          <div className="status-row">
            <span className="muted">Ollama</span>
            <span>
              <span className={`dot ${health?.ollama_available ? "ok" : "warn"}`} />{" "}
              {health?.ollama_available ? "Online" : "Offline"}
            </span>
          </div>
        </div>
      </aside>

      <main className="main-content">
        {connectionError && view !== "settings" && (
          <div className="alert error">
            <strong>Backend unreachable:</strong> {connectionError}
          </div>
        )}

        {view === "dashboard" && (
          <Dashboard
            stats={stats}
            projects={projects}
            health={health}
            loading={loading}
            onRefresh={() => void loadAll()}
            onNewProject={() => setView("new_project")}
            onOpenProject={(project) => {
              setActiveProject(project);
              setView("workspace");
            }}
          />
        )}

        {view === "new_project" && (
          <NewProject
            onCancel={() => setView("dashboard")}
            onCreated={(created) => {
              setActiveProject(created);
              void loadAll();
              setView("workspace");
            }}
          />
        )}

        {view === "workspace" && activeProject && (
          <ProjectWorkspace
            project={activeProject}
            onBack={() => setView("dashboard")}
            onProjectUpdated={(updated) => {
              setActiveProject(updated);
              void loadAll();
            }}
            onDeleted={() => {
              setActiveProject(null);
              void loadAll();
              setView("dashboard");
            }}
          />
        )}

        {view === "settings" && (
          <Settings
            specs={specs}
            onConnectionTested={(h, s) => {
              setHealth(h);
              setSpecs(s);
              if (h) {
                setConnectionError(null);
                void loadAll();
              }
            }}
          />
        )}
      </main>
    </div>
  );
}
