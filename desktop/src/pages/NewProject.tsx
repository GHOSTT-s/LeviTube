import { useState, type FormEvent } from "react";
import { ArrowLeft, Check } from "lucide-react";
import { api } from "../api/client";
import type { Project, VideoFormat } from "../types";

interface NewProjectProps {
  onCancel: () => void;
  onCreated: (project: Project) => void;
}

export function NewProject({ onCancel, onCreated }: NewProjectProps) {
  const [topic, setTopic] = useState("");
  const [format, setFormat] = useState<VideoFormat>("shorts");
  const [duration, setDuration] = useState(60);
  const [language, setLanguage] = useState("en");
  const [voice, setVoice] = useState("af_heart");
  const [visualStyle, setVisualStyle] = useState("documentary");
  const [targetAudience, setTargetAudience] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleFormatChange = (next: VideoFormat) => {
    setFormat(next);
    setDuration(next === "shorts" ? 60 : 480);
  };

  const handleSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (topic.trim().length < 3) {
      setError("Enter a topic of at least 3 characters.");
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      const created = await api.createProject({
        topic: topic.trim(),
        format,
        target_duration_sec: duration,
        language,
        narration_voice: voice,
        visual_style: visualStyle,
        target_audience: targetAudience.trim(),
      });
      onCreated(created);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to create project.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div>
      <div className="page-header">
        <div>
          <h1 className="page-title">New Project</h1>
          <p className="page-subtitle">
            Configure your topic, aspect ratio, duration, voice, and visual direction.
          </p>
        </div>
        <button className="btn btn-secondary" onClick={onCancel}>
          <ArrowLeft size={15} />
          Back
        </button>
      </div>

      {error && <div className="alert error">{error}</div>}

      <form className="card" onSubmit={handleSubmit}>
        <div className="form-grid">
          <div className="form-field full">
            <label htmlFor="topic">Video Topic</label>
            <input
              id="topic"
              className="input"
              placeholder="e.g., How deep-sea hydrothermal vents sustain life without sunlight"
              value={topic}
              onChange={(e) => setTopic(e.target.value)}
              required
            />
          </div>

          <div className="form-field">
            <label htmlFor="format">Video Format</label>
            <select
              id="format"
              className="select"
              value={format}
              onChange={(e) => handleFormatChange(e.target.value as VideoFormat)}
            >
              <option value="shorts">YouTube Shorts (Vertical 9:16 — 1080×1920)</option>
              <option value="long_form">YouTube Long-Form (Landscape 16:9 — 1920×1080)</option>
            </select>
          </div>

          <div className="form-field">
            <label htmlFor="duration">Target Duration (seconds)</label>
            <input
              id="duration"
              type="number"
              min={15}
              max={3600}
              className="input"
              value={duration}
              onChange={(e) => setDuration(Number(e.target.value) || 60)}
            />
          </div>

          <div className="form-field">
            <label htmlFor="language">Language</label>
            <select
              id="language"
              className="select"
              value={language}
              onChange={(e) => setLanguage(e.target.value)}
            >
              <option value="en">English (en)</option>
              <option value="es">Spanish (es)</option>
              <option value="fr">French (fr)</option>
              <option value="de">German (de)</option>
              <option value="pt">Portuguese (pt)</option>
            </select>
          </div>

          <div className="form-field">
            <label htmlFor="voice">Narration Voice (Local TTS)</label>
            <select
              id="voice"
              className="select"
              value={voice}
              onChange={(e) => setVoice(e.target.value)}
            >
              <option value="af_heart">Kokoro — af_heart (Warm Female)</option>
              <option value="am_michael">Kokoro — am_michael (Clear Male)</option>
              <option value="bf_emma">Kokoro — bf_emma (British Female)</option>
              <option value="bm_george">Kokoro — bm_george (British Male)</option>
              <option value="piper_en_us_lessac">Piper — en_US Lessac (Fallback)</option>
            </select>
          </div>

          <div className="form-field">
            <label htmlFor="visualStyle">Preferred Visual Style</label>
            <select
              id="visualStyle"
              className="select"
              value={visualStyle}
              onChange={(e) => setVisualStyle(e.target.value)}
            >
              <option value="documentary">Documentary / Archival</option>
              <option value="minimal_explainer">Minimal Explainer Graphics</option>
              <option value="cinematic_nature">Cinematic / Science & Nature</option>
              <option value="tech_breakdown">Tech & Diagram Breakdown</option>
            </select>
          </div>

          <div className="form-field">
            <label htmlFor="audience">Target Audience (Optional)</label>
            <input
              id="audience"
              className="input"
              placeholder="e.g., Curious general audience, students, developers"
              value={targetAudience}
              onChange={(e) => setTargetAudience(e.target.value)}
            />
          </div>
        </div>

        <div style={{ marginTop: 22, display: "flex", justifyContent: "flex-end", gap: 10 }}>
          <button type="button" className="btn btn-secondary" onClick={onCancel}>
            Cancel
          </button>
          <button type="submit" className="btn btn-primary" disabled={submitting}>
            <Check size={15} />
            {submitting ? "Creating..." : "Create Project"}
          </button>
        </div>
      </form>
    </div>
  );
}
