import { useCallback, useEffect, useState } from "react";
import {
  ArrowLeft,
  ExternalLink,
  FileText,
  Folder,
  Globe,
  RefreshCw,
  Search,
  Sparkles,
  Trash2,
} from "lucide-react";
import { api } from "../api/client";
import type {
  OllamaStatus,
  Project,
  ResearchBrief,
  ResearchProvider,
  ScriptVersion,
} from "../types";

interface ProjectWorkspaceProps {
  project: Project;
  onBack: () => void;
  onProjectUpdated: (project: Project) => void;
  onDeleted: (projectId: string) => void;
}

type Tab = "overview" | "research" | "script";

export function ProjectWorkspace({
  project,
  onBack,
  onProjectUpdated,
  onDeleted,
}: ProjectWorkspaceProps) {
  const [tab, setTab] = useState<Tab>("research");
  const [deleting, setDeleting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Research state
  const [brief, setBrief] = useState<ResearchBrief | null>(null);
  const [providers, setProviders] = useState<ResearchProvider[]>(["wikipedia", "duckduckgo"]);
  const [maxSources, setMaxSources] = useState(6);
  const [researching, setResearching] = useState(false);

  // AI & Script state
  const [ollama, setOllama] = useState<OllamaStatus | null>(null);
  const [selectedModel, setSelectedModel] = useState<string>("");
  const [extraInstructions, setExtraInstructions] = useState("");
  const [script, setScript] = useState<ScriptVersion | null>(null);
  const [generatingScript, setGeneratingScript] = useState(false);

  const loadWorkspaceData = useCallback(async () => {
    try {
      const [existingBrief, existingScript, ollamaStatus] = await Promise.all([
        api.getResearch(project.id),
        api.getLatestScript(project.id),
        api.getOllamaStatus(),
      ]);
      setBrief(existingBrief);
      setScript(existingScript);
      setOllama(ollamaStatus);
      if (ollamaStatus.recommended_model) {
        setSelectedModel((prev) => prev || ollamaStatus.recommended_model || "");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load workspace data.");
    }
  }, [project.id]);

  useEffect(() => {
    void loadWorkspaceData();
  }, [loadWorkspaceData]);

  const toggleProvider = (provider: ResearchProvider) => {
    setProviders((prev) =>
      prev.includes(provider)
        ? prev.length > 1
          ? prev.filter((p) => p !== provider)
          : prev
        : [...prev, provider]
    );
  };

  const handleRunResearch = async () => {
    setResearching(true);
    setError(null);
    try {
      const result = await api.runResearch(project.id, providers, maxSources);
      setBrief(result);
      const updated = await api.getProject(project.id);
      onProjectUpdated(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Research failed.");
    } finally {
      setResearching(false);
    }
  };

  const handleDeleteSource = async (sourceId: string) => {
    setError(null);
    try {
      await api.deleteSource(project.id, sourceId);
      const refreshed = await api.getResearch(project.id);
      setBrief(refreshed);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to remove source.");
    }
  };

  const handleGenerateScript = async () => {
    setGeneratingScript(true);
    setError(null);
    try {
      const created = await api.generateScript(
        project.id,
        selectedModel || undefined,
        extraInstructions
      );
      setScript(created);
      const updated = await api.getProject(project.id);
      onProjectUpdated(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Script generation failed.");
    } finally {
      setGeneratingScript(false);
    }
  };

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

  const sourceMap = new Map((brief?.sources ?? []).map((s) => [s.id, s]));

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">{project.topic}</h1>
          <p className="page-subtitle">
            {project.id} •{" "}
            {project.format === "shorts" ? "YouTube Shorts (9:16)" : "Long-Form (16:9)"} •{" "}
            {project.target_duration_sec}s • Status: {project.status.replace("_", " ")}
          </p>
        </div>
        <div style={{ display: "flex", gap: 10 }}>
          <button className="btn btn-secondary" onClick={onBack}>
            <ArrowLeft size={15} />
            Dashboard
          </button>
          <button className="btn btn-danger" onClick={handleDelete} disabled={deleting}>
            <Trash2 size={15} />
            {deleting ? "Deleting..." : "Delete"}
          </button>
        </div>
      </div>

      <div className="tabs">
        <button
          className={`tab-btn ${tab === "research" ? "active" : ""}`}
          onClick={() => setTab("research")}
        >
          <Search size={15} />
          1. Research ({brief?.sources.length ?? 0})
        </button>
        <button
          className={`tab-btn ${tab === "script" ? "active" : ""}`}
          onClick={() => setTab("script")}
        >
          <FileText size={15} />
          2. Script {script ? `(v${script.version_number})` : ""}
        </button>
        <button
          className={`tab-btn ${tab === "overview" ? "active" : ""}`}
          onClick={() => setTab("overview")}
        >
          <Folder size={15} />
          Project Info
        </button>
      </div>

      {error && <div className="alert error">{error}</div>}

      {tab === "research" && (
        <div>
          <div className="card" style={{ marginBottom: 18 }}>
            <h2 className="section-title">Online Research Controls</h2>
            <div style={{ display: "flex", flexWrap: "wrap", gap: 14, alignItems: "center" }}>
              <label style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 13 }}>
                <input
                  type="checkbox"
                  checked={providers.includes("wikipedia")}
                  onChange={() => toggleProvider("wikipedia")}
                />
                Wikipedia (CC BY-SA 4.0)
              </label>
              <label style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 13 }}>
                <input
                  type="checkbox"
                  checked={providers.includes("duckduckgo")}
                  onChange={() => toggleProvider("duckduckgo")}
                />
                DuckDuckGo Web Extraction
              </label>
              <label style={{ display: "flex", alignItems: "center", gap: 8, fontSize: 13 }}>
                Max sources:
                <select
                  className="select"
                  style={{ width: 80, padding: "6px 8px" }}
                  value={maxSources}
                  onChange={(e) => setMaxSources(Number(e.target.value))}
                >
                  <option value={4}>4</option>
                  <option value={6}>6</option>
                  <option value={8}>8</option>
                  <option value={10}>10</option>
                </select>
              </label>
              <button
                className="btn btn-primary"
                onClick={handleRunResearch}
                disabled={researching}
              >
                <Globe size={15} />
                {researching ? "Researching..." : brief ? "Re-run Research" : "Run Online Research"}
              </button>
            </div>
          </div>

          {brief?.warnings && brief.warnings.length > 0 && (
            <div className="alert warn">
              <strong>Research Notes:</strong>
              <ul style={{ margin: "6px 0 0 18px", padding: 0 }}>
                {brief.warnings.map((w) => (
                  <li key={w}>{w}</li>
                ))}
              </ul>
            </div>
          )}

          {brief && (
            <>
              <div className="card" style={{ marginBottom: 18 }}>
                <div
                  style={{
                    display: "flex",
                    justifyContent: "space-between",
                    alignItems: "center",
                    marginBottom: 10,
                  }}
                >
                  <h2 className="section-title" style={{ margin: 0 }}>
                    Structured Research Brief
                  </h2>
                  <button className="btn btn-primary" onClick={() => setTab("script")}>
                    <Sparkles size={15} />
                    Proceed to Script Generation
                  </button>
                </div>
                <p style={{ marginTop: 0, lineHeight: 1.55, fontSize: 14 }}>{brief.summary}</p>
                {brief.key_facts.length > 0 && (
                  <>
                    <div className="kv-label" style={{ marginTop: 14 }}>
                      Extracted Key Facts
                    </div>
                    <ul style={{ margin: "6px 0 0 18px", padding: 0, lineHeight: 1.5, fontSize: 13 }}>
                      {brief.key_facts.slice(0, 8).map((kf, idx) => (
                        <li key={`${kf.source_id}-${idx}`} style={{ marginBottom: 6 }}>
                          {kf.fact}{" "}
                          <span className="badge" style={{ marginLeft: 4 }}>
                            {kf.source_id}
                          </span>
                        </li>
                      ))}
                    </ul>
                  </>
                )}
              </div>

              <div className="card">
                <h2 className="section-title">Sources ({brief.sources.length})</h2>
                {brief.sources.length === 0 ? (
                  <p className="muted">No sources stored yet.</p>
                ) : (
                  <div className="project-list">
                    {brief.sources.map((src) => (
                      <div key={src.id} className="source-card">
                        <div
                          style={{
                            display: "flex",
                            justifyContent: "space-between",
                            alignItems: "flex-start",
                            gap: 12,
                          }}
                        >
                          <div>
                            <div style={{ fontWeight: 600, fontSize: 14, marginBottom: 4 }}>
                              {src.title}
                            </div>
                            <a
                              className="source-link"
                              href={src.url}
                              target="_blank"
                              rel="noreferrer"
                            >
                              {src.url} <ExternalLink size={11} style={{ display: "inline" }} />
                            </a>
                          </div>
                          <div style={{ display: "flex", gap: 6, alignItems: "center" }}>
                            <span className="badge">{src.id}</span>
                            <span
                              className={`badge ${
                                src.reliability_status === "verified" ? "ok" : "warn"
                              }`}
                            >
                              {src.reliability_status.replace("_", " ")}
                            </span>
                            <button
                              className="btn btn-secondary"
                              style={{ padding: "4px 8px" }}
                              onClick={() => void handleDeleteSource(src.id)}
                              title="Remove source"
                            >
                              <Trash2 size={13} />
                            </button>
                          </div>
                        </div>
                        <p className="muted" style={{ margin: "8px 0 6px", lineHeight: 1.45 }}>
                          {src.summary || src.raw_excerpt.slice(0, 260)}
                        </p>
                        <div className="muted" style={{ fontSize: 11 }}>
                          Publisher: {src.publisher || "Unknown"} • License:{" "}
                          {src.license_info || "Unspecified"}
                          {src.published_at ? ` • Updated: ${src.published_at}` : ""}
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </>
          )}
        </div>
      )}

      {tab === "script" && (
        <div>
          <div className="card" style={{ marginBottom: 18 }}>
            <div
              style={{
                display: "flex",
                justifyContent: "space-between",
                alignItems: "center",
                marginBottom: 12,
              }}
            >
              <h2 className="section-title" style={{ margin: 0 }}>
                Local AI Script Generation (Ollama)
              </h2>
              <button
                className="btn btn-secondary"
                onClick={() => void loadWorkspaceData()}
                title="Refresh Ollama status"
              >
                <RefreshCw size={14} />
                Check Ollama
              </button>
            </div>

            {ollama && !ollama.available && (
              <div className="alert warn">
                <strong>Ollama Offline:</strong> {ollama.error}
              </div>
            )}

            {ollama?.available && ollama.models.length === 0 && (
              <div className="alert warn">{ollama.error}</div>
            )}

            {(!brief || brief.sources.length === 0) && (
              <div className="alert warn">
                Run online research first so the generated script is grounded in verified sources.
              </div>
            )}

            <div className="form-grid" style={{ marginBottom: 14 }}>
              <div className="form-field">
                <label htmlFor="ollama-model">Local Ollama Model</label>
                <select
                  id="ollama-model"
                  className="select"
                  value={selectedModel}
                  onChange={(e) => setSelectedModel(e.target.value)}
                  disabled={!ollama?.available || (ollama?.models.length ?? 0) === 0}
                >
                  {ollama?.models.length ? (
                    ollama.models.map((m) => (
                      <option key={m} value={m}>
                        {m}
                      </option>
                    ))
                  ) : (
                    <option value="">No local models detected</option>
                  )}
                </select>
              </div>
              <div className="form-field">
                <label htmlFor="extra-instructions">Optional Script Direction</label>
                <input
                  id="extra-instructions"
                  className="input"
                  placeholder="e.g., Emphasize surprising facts, keep tone calm and curious"
                  value={extraInstructions}
                  onChange={(e) => setExtraInstructions(e.target.value)}
                />
              </div>
            </div>

            <button
              className="btn btn-primary"
              onClick={handleGenerateScript}
              disabled={
                generatingScript ||
                !brief ||
                brief.sources.length === 0 ||
                !ollama?.available ||
                ollama.models.length === 0
              }
            >
              <Sparkles size={15} />
              {generatingScript
                ? "Generating Script with Local AI..."
                : script
                ? "Generate New Script Version"
                : "Generate Script"}
            </button>
          </div>

          {script && (
            <div className="card">
              <div
                style={{
                  display: "flex",
                  justifyContent: "space-between",
                  alignItems: "center",
                  marginBottom: 12,
                }}
              >
                <div>
                  <h2 className="section-title" style={{ margin: 0 }}>
                    {script.title}
                  </h2>
                  <div className="muted" style={{ fontSize: 12, marginTop: 4 }}>
                    Version {script.version_number} • Model: {script.model_used} •{" "}
                    {script.sections.length} sections •{" "}
                    {script.is_approved ? "Approved" : "Pending review (Phase 3 editor)"}
                  </div>
                </div>
              </div>

              {script.unverified_citations.length > 0 && (
                <div className="alert warn">
                  Stripped unverified citation IDs not found in research:{" "}
                  {script.unverified_citations.join(", ")}
                </div>
              )}

              <div className="project-list">
                {script.sections.map((sec) => (
                  <div key={sec.id} className="script-section-card">
                    <div
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "center",
                        marginBottom: 8,
                      }}
                    >
                      <div style={{ display: "flex", gap: 8, alignItems: "center" }}>
                        <span className="badge shorts">{sec.kind.toUpperCase()}</span>
                        <strong>{sec.heading}</strong>
                      </div>
                      <span className="badge">~{sec.estimated_duration_sec}s</span>
                    </div>
                    <p style={{ margin: "0 0 10px", lineHeight: 1.55, fontSize: 14 }}>
                      {sec.narration}
                    </p>
                    <div className="muted" style={{ fontSize: 12, marginBottom: 6 }}>
                      <strong>Visual cue:</strong> {sec.visual_description}
                    </div>
                    {sec.source_ids.length > 0 && (
                      <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                        {sec.source_ids.map((sid) => {
                          const src = sourceMap.get(sid);
                          return (
                            <span key={sid} className="badge ok" title={src?.url || sid}>
                              {sid}
                              {src ? `: ${src.title.slice(0, 36)}` : ""}
                            </span>
                          );
                        })}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}

      {tab === "overview" && (
        <>
          <div className="card" style={{ marginBottom: 18 }}>
            <h2 className="section-title">Project Configuration</h2>
            <div className="kv-grid">
              <div className="kv-item">
                <div className="kv-label">Status</div>
                <div className="kv-value">{project.status.replace("_", " ")}</div>
              </div>
              <div className="kv-item">
                <div className="kv-label">Script Approved</div>
                <div className="kv-value">
                  {project.script_approved ? "Approved" : "Pending approval"}
                </div>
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
          </div>
        </>
      )}
    </div>
  );
}
