import { useCallback, useEffect, useState } from "react";
import { CheckCircle2, Download, Film, Lock, Play } from "lucide-react";
import { api, getBackendUrl } from "../api/client";
import type { CaptionStyle, Project, RenderData } from "../types";

interface ProductionPanelProps {
  project: Project;
  onStatusChanged: () => void;
}

export function ProductionPanel({ project, onStatusChanged }: ProductionPanelProps) {
  const [render, setRender] = useState<RenderData | null>(null);
  const [captionStyle, setCaptionStyle] = useState<CaptionStyle>(
    project.format === "shorts" ? "shorts_bold" : "standard"
  );
  const [fps, setFps] = useState(30);
  const [bgMusicPath, setBgMusicPath] = useState("");
  const [bgMusicVolume, setBgMusicVolume] = useState(0.15);
  const [renderingMode, setRenderingMode] = useState<"preview" | "full" | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadRender = useCallback(async () => {
    try {
      const existing = await api.getRenderStatus(project.id);
      setRender(existing);
      if (existing) {
        setCaptionStyle(existing.caption_style);
        setFps(existing.fps);
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load render state.");
    }
  }, [project.id]);

  useEffect(() => {
    void loadRender();
  }, [loadRender]);

  const handleRender = async (previewMode: boolean) => {
    setRenderingMode(previewMode ? "preview" : "full");
    setError(null);
    try {
      const result = await api.renderVideo(project.id, {
        caption_style: captionStyle,
        fps,
        preview_mode: previewMode,
        bg_music_path: bgMusicPath.trim(),
        bg_music_volume: bgMusicVolume,
      });
      setRender(result);
      onStatusChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Video rendering failed.");
    } finally {
      setRenderingMode(null);
    }
  };

  const base = getBackendUrl();
  const videoSrc = render ? `${base}${render.video_url}` : "";

  return (
    <div>
      {!project.script_approved && (
        <div className="alert warn" style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <Lock size={16} />
          <span>
            <strong>Approval Required:</strong> Approve the script, generate narration, and source
            visuals before rendering video.
          </span>
        </div>
      )}

      {error && <div className="alert error">{error}</div>}

      <div className="card" style={{ marginBottom: 18 }}>
        <h2 className="section-title">FFmpeg Video Production Controls</h2>
        <div className="form-grid" style={{ marginBottom: 16 }}>
          <div className="form-field">
            <label htmlFor="caption-style">Caption Style (SRT + ASS)</label>
            <select
              id="caption-style"
              className="select"
              value={captionStyle}
              onChange={(e) => setCaptionStyle(e.target.value as CaptionStyle)}
            >
              <option value="shorts_bold">Shorts Bold (Word-Highlighted Large)</option>
              <option value="bold_clean">Bold Clean (High Contrast)</option>
              <option value="standard">Standard Subtitles (Long-Form)</option>
              <option value="none">No Burned Captions (Export SRT/ASS only)</option>
            </select>
          </div>

          <div className="form-field">
            <label htmlFor="render-fps">Frame Rate</label>
            <select
              id="render-fps"
              className="select"
              value={fps}
              onChange={(e) => setFps(Number(e.target.value))}
            >
              <option value={24}>24 fps (Cinematic / Lower CPU)</option>
              <option value={30}>30 fps (Standard YouTube)</option>
            </select>
          </div>

          <div className="form-field">
            <label htmlFor="bg-music">Optional Local Background Music Path (MP3/WAV)</label>
            <input
              id="bg-music"
              className="input"
              placeholder="Leave blank for narration only, or paste local audio path"
              value={bgMusicPath}
              onChange={(e) => setBgMusicPath(e.target.value)}
            />
          </div>

          <div className="form-field">
            <label htmlFor="bg-vol">
              Background Music Volume: {Math.round(bgMusicVolume * 100)}%
            </label>
            <input
              id="bg-vol"
              type="range"
              min={0.05}
              max={0.45}
              step={0.05}
              value={bgMusicVolume}
              onChange={(e) => setBgMusicVolume(Number(e.target.value))}
            />
          </div>
        </div>

        <div style={{ display: "flex", gap: 10, flexWrap: "wrap" }}>
          <button
            className="btn btn-secondary"
            onClick={() => void handleRender(true)}
            disabled={renderingMode !== null || !project.script_approved}
          >
            <Play size={15} />
            {renderingMode === "preview"
              ? "Rendering Fast Preview..."
              : "Render Fast Preview (540p)"}
          </button>
          <button
            className="btn btn-primary"
            onClick={() => void handleRender(false)}
            disabled={renderingMode !== null || !project.script_approved}
          >
            <Film size={15} />
            {renderingMode === "full"
              ? "Rendering Full HD Video..."
              : `Render Full HD (${project.format === "shorts" ? "1080×1920" : "1920×1080"})`}
          </button>
        </div>
      </div>

      {render && (
        <div className="card">
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              marginBottom: 14,
              flexWrap: "wrap",
              gap: 10,
            }}
          >
            <div style={{ display: "flex", alignItems: "center", gap: 8 }}>
              <h2 className="section-title" style={{ margin: 0 }}>
                Rendered Video Preview
              </h2>
              <span className="badge ok">
                <CheckCircle2 size={12} />
                ffprobe Verified ({render.resolution} • {render.aspect_ratio})
              </span>
            </div>
            <div style={{ display: "flex", gap: 8 }}>
              <a
                className="btn btn-secondary"
                href={`${base}/api/projects/${project.id}/video/captions/srt`}
                download
                style={{ textDecoration: "none" }}
              >
                <Download size={14} />
                SRT
              </a>
              <a
                className="btn btn-secondary"
                href={`${base}/api/projects/${project.id}/video/captions/ass`}
                download
                style={{ textDecoration: "none" }}
              >
                <Download size={14} />
                ASS
              </a>
            </div>
          </div>

          <div
            style={{
              background: "#000",
              borderRadius: 8,
              overflow: "hidden",
              marginBottom: 14,
              display: "flex",
              justifyContent: "center",
            }}
          >
            <video
              key={videoSrc}
              controls
              src={videoSrc}
              style={{ maxHeight: 460, maxWidth: "100%" }}
            />
          </div>

          <div className="kv-grid">
            <div className="kv-item">
              <div className="kv-label">Duration</div>
              <div className="kv-value">{render.validation.duration_sec.toFixed(2)}s</div>
            </div>
            <div className="kv-item">
              <div className="kv-label">Resolution & Ratio</div>
              <div className="kv-value">
                {render.validation.width}×{render.validation.height} ({render.validation.aspect_ratio})
              </div>
            </div>
            <div className="kv-item">
              <div className="kv-label">Streams</div>
              <div className="kv-value">
                Video: {render.validation.has_video ? "OK" : "Missing"} • Audio:{" "}
                {render.validation.has_audio ? "OK" : "Missing"}
              </div>
            </div>
            <div className="kv-item">
              <div className="kv-label">File Size</div>
              <div className="kv-value">
                {(render.validation.file_size_bytes / (1024 * 1024)).toFixed(2)} MB
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
