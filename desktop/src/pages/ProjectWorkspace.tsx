import { useState } from "react";
import { ArrowLeft, Folder, Trash2 } from "lucide-react";
import { api } from "../api/client";
import type { Project } from "../types";

interface ProjectWorkspaceProps {
  project: Project;
  onBack: () => void;
  onDeleted: (projectId: string) => void;
}

export function ProjectWorkspace({ project, onBack, onDeleted }: ProjectWorkspaceProps) {
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleDelete = async () => {
    setDeleting(true);
    setError(null);
    try {
      await api.deleteProject(project.id);
      onDeleted(project.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete project.");
      setDeleting(false);
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">{project.topic}</h1>
          <p className="page-subtitle">
            {project.id} • {project.format === "shorts" ? "YouTube Shorts (9:16)" : "Long-Form (16:9)"} •{" "}
            {project.target_duration_sec}s
          </p>
        </div>
        <div style={{ display: "flex", gap: 10 }}>
          <button className="btn btn-secondary" onClick={onBack}>
            <ArrowLeft size={15} />
            Dashboard
          </button>
          <button className="btn btn-danger" onClick={handleDelete} disabled={deleting}>
            <Trash2 size={15} />
            {deleting ? "Deleting..." : "Delete Project"}
          </button>
        </div>
      </div>

      {error && <div className="alert error">{error}</div>}

      <div className="card" style={{ marginBottom: 18 }}>
        <h2 className="section-title">Project Configuration</h2>
        <div className="kv-grid">
          <div className="kv-item">
            <div className="kv-label">Status</div>
            <div className="kv-value">{project.status.replace("_", " ")}</div>
          </div>
          <div className="kv-item">
            <div className="kv-label">Script Approved</div>
            <div className="kv-value">{project.script_approved ? "Approved" : "Pending approval"}</div>
          </div>
          <div className="kv-item">
            <div className="kv-label">Narration Voice</div>
            <div className="kv-value">{project.narration_voice}</div>
          </div>
          <div className="kv-item">
            <div className="kv-label">Visual Style</div>
            <div className="kv-value">{project.visual_style}</div>
          </div>
          <div className="kv-item">
            <div className="kv-label">Language</div>
            <div className="kv-value">{project.language}</div>
          </div>
          <div className="kv-item">
            <div className="kv-label">Target Audience</div>
            <div className="kv-value">{project.target_audience || "General"}</div>
          </div>
        </div>
      </div>

      <div className="card">
        <h2 className="section-title" style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <Folder size={16} />
          Local Project Workspace
        </h2>
        <div className="muted" style={{ fontFamily: "monospace", fontSize: 12 }}>
          {project.workspace_path}
        </div>
        <div className="folder-chips">
          {project.folders.map((folder) => (
            <span key={folder} className="folder-chip">
              {folder}/
            </span>
          ))}
        </div>
        <p className="muted" style={{ marginTop: 14, marginBottom: 0 }}>
          Phase 1 foundation complete. Next up in Phase 2: Online research, source extraction, Ollama
          connection, and script generation will attach directly to this workspace.
        </p>
      </div>
    </div>
  );
}
