import { useState } from "react";
import { Cpu, RefreshCw } from "lucide-react";
import { api, getBackendUrl, setBackendUrl } from "../api/client";
import type { HealthResponse, SystemSpecs } from "../types";

interface SettingsProps {
  specs: SystemSpecs | null;
  onConnectionTested: (health: HealthResponse | null, specs: SystemSpecs | null) => void;
}

export function Settings({ specs, onConnectionTested }: SettingsProps) {
  const [urlInput, setUrlInput] = useState(getBackendUrl());
  const [testing, setTesting] = useState(false);
  const [feedback, setFeedback] = useState<{ kind: "ok" | "error"; text: string } | null>(null);

  const handleTest = async () => {
    setTesting(true);
    setFeedback(null);
    setBackendUrl(urlInput);
    try {
      const [health, nextSpecs] = await Promise.all([api.getHealth(), api.getSystemSpecs()]);
      onConnectionTested(health, nextSpecs);
      setFeedback({
        kind: "ok",
        text: `Connected to ${health.app} v${health.version} (database: ${health.database_ok ? "OK" : "error"}).`,
      });
    } catch (err) {
      onConnectionTested(null, null);
      setFeedback({
        kind: "error",
        text: err instanceof Error ? err.message : "Connection failed.",
      });
    } finally {
      setTesting(false);
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">Settings & System Specs</h1>
          <p className="page-subtitle">
            Local backend connection, detected hardware, and CPU-friendly Ollama model guidance.
          </p>
        </div>
      </div>

      <div className="card" style={{ marginBottom: 18 }}>
        <h2 className="section-title">Backend Connection</h2>
        {feedback && <div className={`alert ${feedback.kind}`}>{feedback.text}</div>}
        <div style={{ display: "flex", gap: 10 }}>
          <input
            className="input"
            value={urlInput}
            onChange={(e) => setUrlInput(e.target.value)}
            placeholder="http://127.0.0.1:8765"
          />
          <button className="btn btn-primary" onClick={handleTest} disabled={testing}>
            <RefreshCw size={15} />
            {testing ? "Testing..." : "Save & Test"}
          </button>
        </div>
      </div>

      {specs && (
        <>
          {specs.warnings.length > 0 && (
            <div className="alert warn">
              <strong>System Notes:</strong>
              <ul style={{ margin: "6px 0 0 18px", padding: 0 }}>
                {specs.warnings.map((w) => (
                  <li key={w}>{w}</li>
                ))}
              </ul>
            </div>
          )}

          <div className="card" style={{ marginBottom: 18 }}>
            <h2 className="section-title" style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <Cpu size={16} />
              Detected Hardware & Dependencies
            </h2>
            <div className="kv-grid">
              <div className="kv-item">
                <div className="kv-label">Operating System</div>
                <div className="kv-value">{specs.os}</div>
              </div>
              <div className="kv-item">
                <div className="kv-label">CPU</div>
                <div className="kv-value">
                  {specs.cpu_model} ({specs.cpu_cores_logical} logical cores)
                </div>
              </div>
              <div className="kv-item">
                <div className="kv-label">Memory (RAM)</div>
                <div className="kv-value">
                  {specs.ram_available_gb} GB available / {specs.ram_total_gb} GB total
                </div>
              </div>
              <div className="kv-item">
                <div className="kv-label">Disk Storage</div>
                <div className="kv-value">
                  {specs.disk_free_gb} GB free / {specs.disk_total_gb} GB total
                </div>
              </div>
              <div className="kv-item">
                <div className="kv-label">GPU</div>
                <div className="kv-value">{specs.gpu_detected}</div>
              </div>
              <div className="kv-item">
                <div className="kv-label">FFmpeg</div>
                <div className="kv-value">
                  {specs.ffmpeg_available ? specs.ffmpeg_version : "Not installed"}
                </div>
              </div>
              <div className="kv-item">
                <div className="kv-label">Ollama ({specs.ollama_url})</div>
                <div className="kv-value">
                  {specs.ollama_available
                    ? `Online (${specs.ollama_models.length} model(s) installed)`
                    : "Not reachable"}
                </div>
              </div>
              <div className="kv-item">
                <div className="kv-label">Installed Ollama Models</div>
                <div className="kv-value">
                  {specs.ollama_models.length > 0 ? specs.ollama_models.join(", ") : "None detected"}
                </div>
              </div>
            </div>
          </div>

          <div className="card">
            <h2 className="section-title">Recommended Local Models for This Machine</h2>
            <div className="project-list">
              {specs.recommended_models.map((m) => (
                <div key={m.name} className="kv-item">
                  <div style={{ display: "flex", justifyContent: "space-between", marginBottom: 4 }}>
                    <strong>{m.name}</strong>
                    <span className="badge">
                      {m.size_hint} • min {m.min_ram_gb} GB RAM
                    </span>
                  </div>
                  <div className="muted">{m.reason}</div>
                </div>
              ))}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
