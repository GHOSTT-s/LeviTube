import { FolderOpen, Plus, RefreshCw } from "lucide-react";
import type { DashboardStats, HealthResponse, Project } from "../types";

interface DashboardProps {
  stats: DashboardStats | null;
  projects: Project[];
  health: HealthResponse | null;
  loading: boolean;
  onRefresh: () => void;
  onNewProject: () => void;
  onOpenProject: (project: Project) => void;
}

export function Dashboard({
  stats,
  projects,
  health,
  loading,
  onRefresh,
  onNewProject,
  onOpenProject,
}: DashboardProps) {
  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Dashboard</h1>
          <p className="page-subtitle">
            Local faceless YouTube production studio — private, offline-first, zero paid API keys.
          </p>
        </div>
        <div style={{ display: "flex", gap: 10 }}>
          <button className="btn btn-secondary" onClick={onRefresh} disabled={loading}>
            <RefreshCw size={15} />
            Refresh
          </button>
          <button className="btn btn-primary" onClick={onNewProject}>
            <Plus size={15} />
            New Project
          </button>
        </div>
      </div>

      <div className="stats-grid">
        <div className="card">
          <div className="stat-label">Total Projects</div>
          <div className="stat-value">{stats?.total_projects ?? 0}</div>
        </div>
        <div className="card">
          <div className="stat-label">Completed Videos</div>
          <div className="stat-value">{stats?.completed_videos ?? 0}</div>
        </div>
        <div className="card">
          <div className="stat-label">Draft Projects</div>
          <div className="stat-value">{stats?.draft_projects ?? 0}</div>
        </div>
        <div className="card">
          <div className="stat-label">Free Disk Space</div>
          <div className="stat-value">
            {health ? `${health.disk_free_gb.toFixed(1)} GB` : "--"}
          </div>
        </div>
      </div>

      <div className="card">
        <h2 className="section-title">Recent Projects</h2>
        {projects.length === 0 ? (
          <div style={{ padding: "24px 8px", textAlign: "center" }}>
            <p className="muted" style={{ marginBottom: 14 }}>
              No projects yet. Create your first YouTube Short or long-form video project.
            </p>
            <button className="btn btn-primary" onClick={onNewProject}>
              <Plus size={15} />
              Create First Project
            </button>
          </div>
        ) : (
          <div className="project-list">
            {projects.map((project) => (
              <div
                key={project.id}
                className="project-row"
                onClick={() => onOpenProject(project)}
                role="button"
                tabIndex={0}
                onKeyDown={(e) => {
                  if (e.key === "Enter" || e.key === " ") onOpenProject(project);
                }}
              >
                <div>
                  <div style={{ fontWeight: 600, fontSize: 14, marginBottom: 4 }}>
                    {project.topic}
                  </div>
                  <div className="muted" style={{ fontSize: 12 }}>
                    {project.id} • {project.target_duration_sec}s • {project.visual_style} •{" "}
                    {new Date(project.updated_at).toLocaleString()}
                  </div>
                </div>
                <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
                  <span
                    className={`badge ${project.format === "shorts" ? "shorts" : "long"}`}
                  >
                    {project.format === "shorts" ? "Shorts 9:16" : "Long-Form 16:9"}
                  </span>
                  <span className="badge">{project.status.replace("_", " ")}</span>
                  <FolderOpen size={16} color="#8b96ab" />
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
