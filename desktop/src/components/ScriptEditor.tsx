import { useEffect, useState } from "react";
import {
  CheckCircle2,
  ExternalLink,
  Lock,
  Plus,
  RefreshCw,
  Save,
  Trash2,
  XCircle,
} from "lucide-react";
import { api } from "../api/client";
import type {
  ResearchSource,
  ScriptSection,
  ScriptSectionKind,
  ScriptVersion,
} from "../types";

interface ScriptEditorProps {
  projectId: string;
  script: ScriptVersion;
  sources: ResearchSource[];
  selectedModel: string;
  ollamaAvailable: boolean;
  onScriptChanged: (updated: ScriptVersion) => void;
  onApprovalChanged: () => void;
}

const SECTION_KINDS: ScriptSectionKind[] = [
  "hook",
  "intro",
  "section",
  "transition",
  "conclusion",
];

export function ScriptEditor({
  projectId,
  script,
  sources,
  selectedModel,
  ollamaAvailable,
  onScriptChanged,
  onApprovalChanged,
}: ScriptEditorProps) {
  const [title, setTitle] = useState(script.title);
  const [sections, setSections] = useState<ScriptSection[]>(script.sections);
  const [activeId, setActiveId] = useState<string>(script.sections[0]?.id ?? "");
  const [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState(false);
  const [approving, setApproving] = useState(false);
  const [regenInstructions, setRegenInstructions] = useState("");
  const [regeneratingId, setRegeneratingId] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<{ kind: "ok" | "error"; text: string } | null>(null);

  useEffect(() => {
    setTitle(script.title);
    setSections(script.sections);
    setActiveId((prev) =>
      script.sections.some((s) => s.id === prev) ? prev : script.sections[0]?.id ?? ""
    );
    setDirty(false);
  }, [script]);

  const activeSection = sections.find((s) => s.id === activeId) ?? sections[0] ?? null;

  const totalDuration = sections.reduce((acc, s) => acc + (s.estimated_duration_sec || 0), 0);
  const totalWords = sections.reduce(
    (acc, s) => acc + s.narration.trim().split(/\s+/).filter(Boolean).length,
    0
  );

  const patchSection = (sectionId: string, patch: Partial<ScriptSection>) => {
    setSections((prev) => prev.map((s) => (s.id === sectionId ? { ...s, ...patch } : s)));
    setDirty(true);
    setStatusMsg(null);
  };

  const toggleSourceCitation = (sectionId: string, sourceId: string) => {
    const sec = sections.find((s) => s.id === sectionId);
    if (!sec) return;
    const nextIds = sec.source_ids.includes(sourceId)
      ? sec.source_ids.filter((id) => id !== sourceId)
      : [...sec.source_ids, sourceId];
    patchSection(sectionId, { source_ids: nextIds });
  };

  const handleAddSection = () => {
    const newSec: ScriptSection = {
      id: `sec_new_${Date.now().toString(36)}`,
      kind: "section",
      heading: `Section ${sections.length + 1}`,
      narration: "",
      visual_description: "",
      estimated_duration_sec: 12,
      source_ids: [],
    };
    setSections((prev) => [...prev, newSec]);
    setActiveId(newSec.id);
    setDirty(true);
  };

  const handleRemoveSection = (sectionId: string) => {
    if (sections.length <= 1) return;
    const remaining = sections.filter((s) => s.id !== sectionId);
    setSections(remaining);
    if (activeId === sectionId) {
      setActiveId(remaining[0]?.id ?? "");
    }
    setDirty(true);
  };

  const handleSave = async () => {
    setSaving(true);
    setStatusMsg(null);
    try {
      const updated = await api.updateScript(projectId, script.id, title, sections);
      onScriptChanged(updated);
      onApprovalChanged();
      setDirty(false);
      setStatusMsg({ kind: "ok", text: "Script saved. Review and approve before production." });
    } catch (err) {
      setStatusMsg({
        kind: "error",
        text: err instanceof Error ? err.message : "Failed to save script.",
      });
    } finally {
      setSaving(false);
    }
  };

  const handleRegenerateSection = async (sectionId: string) => {
    setRegeneratingId(sectionId);
    setStatusMsg(null);
    try {
      if (dirty) {
        await api.updateScript(projectId, script.id, title, sections);
      }
      const updated = await api.regenerateSection(
        projectId,
        script.id,
        sectionId,
        selectedModel || undefined,
        regenInstructions
      );
      onScriptChanged(updated);
      onApprovalChanged();
      setRegenInstructions("");
      setStatusMsg({ kind: "ok", text: "Section regenerated using local Ollama model." });
    } catch (err) {
      setStatusMsg({
        kind: "error",
        text: err instanceof Error ? err.message : "Section regeneration failed.",
      });
    } finally {
      setRegeneratingId(null);
    }
  };

  const handleApprove = async () => {
    setApproving(true);
    setStatusMsg(null);
    try {
      if (dirty) {
        const saved = await api.updateScript(projectId, script.id, title, sections);
        onScriptChanged(saved);
        setDirty(false);
      }
      await api.approveScript(projectId, script.id);
      const latest = await api.getLatestScript(projectId);
      if (latest) onScriptChanged(latest);
      onApprovalChanged();
      setStatusMsg({ kind: "ok", text: "Script approved! Production stages are now unlocked." });
    } catch (err) {
      setStatusMsg({
        kind: "error",
        text: err instanceof Error ? err.message : "Failed to approve script.",
      });
    } finally {
      setApproving(false);
    }
  };

  const handleReject = async () => {
    setApproving(true);
    setStatusMsg(null);
    try {
      await api.rejectScript(projectId, script.id);
      const latest = await api.getLatestScript(projectId);
      if (latest) onScriptChanged(latest);
      onApprovalChanged();
      setStatusMsg({ kind: "ok", text: "Approval revoked. Edit or regenerate before approving." });
    } catch (err) {
      setStatusMsg({
        kind: "error",
        text: err instanceof Error ? err.message : "Failed to revoke approval.",
      });
    } finally {
      setApproving(false);
    }
  };

  return (
    <div className="card">
      <div
        style={{
          display: "flex",
          flexWrap: "wrap",
          justifyContent: "space-between",
          alignItems: "center",
          gap: 12,
          marginBottom: 16,
        }}
      >
        <div>
          <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <h2 className="section-title" style={{ margin: 0 }}>
              Script Editor (v{script.version_number})
            </h2>
            {script.is_approved && !dirty ? (
              <span className="badge ok">
                <CheckCircle2 size={12} />
                Approved — Production Unlocked
              </span>
            ) : (
              <span className="badge warn">
                <Lock size={12} />
                Pending Approval — Production Locked
              </span>
            )}
          </div>
          <div className="muted" style={{ fontSize: 12, marginTop: 4 }}>
            Model: {script.model_used || "manual"} • {sections.length} sections • ~{totalDuration}s
            • {totalWords} words
          </div>
        </div>

        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <button
            className="btn btn-secondary"
            onClick={() => void handleSave()}
            disabled={saving || !dirty}
          >
            <Save size={14} />
            {saving ? "Saving..." : dirty ? "Save Changes*" : "Saved"}
          </button>
          {script.is_approved && !dirty ? (
            <button
              className="btn btn-danger"
              onClick={() => void handleReject()}
              disabled={approving}
            >
              <XCircle size={14} />
              Revoke Approval
            </button>
          ) : (
            <button
              className="btn btn-primary"
              onClick={() => void handleApprove()}
              disabled={approving}
            >
              <CheckCircle2 size={14} />
              {approving ? "Approving..." : "Approve Script"}
            </button>
          )}
        </div>
      </div>

      {statusMsg && <div className={`alert ${statusMsg.kind}`}>{statusMsg.text}</div>}

      {script.unverified_citations.length > 0 && (
        <div className="alert warn">
          Stripped unverified citation IDs not found in research:{" "}
          {script.unverified_citations.join(", ")}
        </div>
      )}

      <div className="form-field" style={{ marginBottom: 16 }}>
        <label htmlFor="script-title">Script Title</label>
        <input
          id="script-title"
          className="input"
          value={title}
          onChange={(e) => {
            setTitle(e.target.value);
            setDirty(true);
          }}
        />
      </div>

      <div style={{ display: "grid", gridTemplateColumns: "230px 1fr", gap: 16 }}>
        {/* Section Navigation */}
        <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
          <div className="kv-label">Sections</div>
          {sections.map((sec, idx) => (
            <button
              key={sec.id}
              className={`nav-item ${activeSection?.id === sec.id ? "active" : ""}`}
              style={{
                border: "1px solid var(--border)",
                padding: "9px 10px",
                flexDirection: "column",
                alignItems: "flex-start",
                gap: 3,
              }}
              onClick={() => setActiveId(sec.id)}
            >
              <span style={{ fontSize: 11, opacity: 0.8 }}>
                {idx + 1}. {sec.kind.toUpperCase()} • ~{sec.estimated_duration_sec}s
              </span>
              <span style={{ fontSize: 13, fontWeight: 600 }}>{sec.heading}</span>
            </button>
          ))}
          <button className="btn btn-secondary" onClick={handleAddSection} style={{ marginTop: 6 }}>
            <Plus size={14} />
            Add Section
          </button>
        </div>

        {/* Active Section Editor */}
        {activeSection && (
          <div className="script-section-card" style={{ display: "flex", flexDirection: "column", gap: 14 }}>
            <div style={{ display: "grid", gridTemplateColumns: "140px 1fr 110px auto", gap: 10 }}>
              <div className="form-field">
                <label>Kind</label>
                <select
                  className="select"
                  value={activeSection.kind}
                  onChange={(e) =>
                    patchSection(activeSection.id, { kind: e.target.value as ScriptSectionKind })
                  }
                >
                  {SECTION_KINDS.map((k) => (
                    <option key={k} value={k}>
                      {k}
                    </option>
                  ))}
                </select>
              </div>
              <div className="form-field">
                <label>Heading</label>
                <input
                  className="input"
                  value={activeSection.heading}
                  onChange={(e) => patchSection(activeSection.id, { heading: e.target.value })}
                />
              </div>
              <div className="form-field">
                <label>Duration (s)</label>
                <input
                  type="number"
                  min={1}
                  max={600}
                  className="input"
                  value={activeSection.estimated_duration_sec}
                  onChange={(e) =>
                    patchSection(activeSection.id, {
                      estimated_duration_sec: Math.max(1, Number(e.target.value) || 1),
                    })
                  }
                />
              </div>
              <div className="form-field" style={{ justifyContent: "flex-end" }}>
                <button
                  className="btn btn-danger"
                  onClick={() => handleRemoveSection(activeSection.id)}
                  disabled={sections.length <= 1}
                  title="Remove section"
                >
                  <Trash2 size={14} />
                </button>
              </div>
            </div>

            <div className="form-field">
              <label>Spoken Narration</label>
              <textarea
                className="textarea"
                rows={5}
                value={activeSection.narration}
                onChange={(e) => patchSection(activeSection.id, { narration: e.target.value })}
              />
            </div>

            <div className="form-field">
              <label>Visual Scene Description</label>
              <textarea
                className="textarea"
                rows={2}
                value={activeSection.visual_description}
                onChange={(e) =>
                  patchSection(activeSection.id, { visual_description: e.target.value })
                }
              />
            </div>

            {/* Source Citations */}
            <div>
              <div className="kv-label" style={{ marginBottom: 6 }}>
                Linked Research Sources ({activeSection.source_ids.length} cited)
              </div>
              {sources.length === 0 ? (
                <div className="muted">No research sources available.</div>
              ) : (
                <div style={{ display: "flex", flexDirection: "column", gap: 6 }}>
                  {sources.map((src) => {
                    const checked = activeSection.source_ids.includes(src.id);
                    return (
                      <div
                        key={src.id}
                        style={{
                          display: "flex",
                          alignItems: "center",
                          justifyContent: "space-between",
                          gap: 10,
                          fontSize: 12,
                          padding: "6px 8px",
                          borderRadius: 6,
                          background: "var(--surface)",
                          border: "1px solid var(--border)",
                        }}
                      >
                        <label style={{ display: "flex", alignItems: "center", gap: 8, cursor: "pointer" }}>
                          <input
                            type="checkbox"
                            checked={checked}
                            onChange={() => toggleSourceCitation(activeSection.id, src.id)}
                          />
                          <span className="badge">{src.id}</span>
                          <span>{src.title}</span>
                        </label>
                        <a
                          className="source-link"
                          href={src.url}
                          target="_blank"
                          rel="noreferrer"
                          title={src.url}
                        >
                          <ExternalLink size={12} />
                        </a>
                      </div>
                    );
                  })}
                </div>
              )}
            </div>

            {/* Single-section regeneration */}
            <div
              style={{
                borderTop: "1px solid var(--border)",
                paddingTop: 12,
                display: "flex",
                gap: 8,
                alignItems: "center",
              }}
            >
              <input
                className="input"
                placeholder="Optional instruction to rewrite this section (e.g., shorter hook, simpler phrasing)"
                value={regenInstructions}
                onChange={(e) => setRegenInstructions(e.target.value)}
              />
              <button
                className="btn btn-secondary"
                onClick={() => void handleRegenerateSection(activeSection.id)}
                disabled={!ollamaAvailable || regeneratingId !== null}
                style={{ whiteSpace: "nowrap" }}
              >
                <RefreshCw size={14} />
                {regeneratingId === activeSection.id ? "Regenerating..." : "Regenerate Section"}
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
