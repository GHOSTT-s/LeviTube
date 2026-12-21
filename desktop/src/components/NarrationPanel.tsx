import { useCallback, useEffect, useState } from "react";
import { Lock, Mic, RefreshCw, Volume2 } from "lucide-react";
import { api, getBackendUrl } from "../api/client";
import type { NarrationData, Project, TTSEngine, VoiceOption } from "../types";

interface NarrationPanelProps {
  project: Project;
}

export function NarrationPanel({ project }: NarrationPanelProps) {
  const [voices, setVoices] = useState<VoiceOption[]>([]);
  const [narration, setNarration] = useState<NarrationData | null>(null);
  const [voiceId, setVoiceId] = useState(project.narration_voice || "af_heart");
  const [engine, setEngine] = useState<TTSEngine>("auto");
  const [speed, setSpeed] = useState(1.0);
  const [volume, setVolume] = useState(1.0);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    try {
      const [voiceList, existing] = await Promise.all([
        api.listVoices(),
        api.getNarration(project.id),
      ]);
      setVoices(voiceList);
      setNarration(existing);
      if (existing) {
        setVoiceId(existing.voice_id);
        setSpeed(existing.speed);
        setVolume(existing.volume);
      } else {
        const firstReady = voiceList.find((v) => v.available);
        if (firstReady && !voiceList.some((v) => v.id === voiceId && v.available)) {
          setVoiceId(firstReady.id);
        }
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load narration settings.");
    }
  }, [project.id, voiceId]);

  useEffect(() => {
    void loadData();
  }, [loadData]);

  const handleGenerate = async () => {
    setGenerating(true);
    setError(null);
    try {
      const result = await api.generateNarration(project.id, {
        voice_id: voiceId,
        engine,
        speed,
        volume,
      });
      setNarration(result);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Narration generation failed.");
    } finally {
      setGenerating(false);
    }
  };

  const availableEngines = voices.filter((v) => v.available);
  const resolvedAudioSrc = narration ? `${getBackendUrl()}${narration.audio_url}` : "";

  return (
    <div>
      {!project.script_approved && (
        <div className="alert warn" style={{ display: "flex", alignItems: "center", gap: 8 }}>
          <Lock size={16} />
          <span>
            <strong>Approval Required:</strong> Review and approve the script in the Script tab
            before generating narration.
          </span>
        </div>
      )}

      {error && <div className="alert error">{error}</div>}

      <div className="card" style={{ marginBottom: 18 }}>
        <div
          style={{
            display: "flex",
            justifyContent: "space-between",
            alignItems: "center",
            marginBottom: 14,
          }}
        >
          <h2 className="section-title" style={{ margin: 0 }}>
            Local TTS Narration Controls
          </h2>
          <button className="btn btn-secondary" onClick={() => void loadData()}>
            <RefreshCw size={14} />
            Refresh Engines
          </button>
        </div>

        {availableEngines.length === 0 && (
          <div className="alert warn">
            No local TTS engine is currently detected on this machine. On Windows 10/11, built-in
            offline SAPI works automatically; for neural voices install Kokoro (`pip install kokoro
            soundfile`) or Piper CLI.
          </div>
        )}

        <div className="form-grid" style={{ marginBottom: 16 }}>
          <div className="form-field">
            <label htmlFor="tts-voice">Voice</label>
            <select
              id="tts-voice"
              className="select"
              value={voiceId}
              onChange={(e) => setVoiceId(e.target.value)}
            >
              {voices.map((v) => (
                <option key={v.id} value={v.id}>
                  {v.name} {v.available ? "✓ Ready" : "(Not installed)"}
                </option>
              ))}
            </select>
          </div>

          <div className="form-field">
            <label htmlFor="tts-engine">TTS Engine</label>
            <select
              id="tts-engine"
              className="select"
              value={engine}
              onChange={(e) => setEngine(e.target.value as TTSEngine)}
            >
              <option value="auto">Auto (Best installed local engine)</option>
              <option value="kokoro">Kokoro TTS</option>
              <option value="piper">Piper TTS</option>
              <option value="windows_sapi">Windows SAPI (Offline Built-in)</option>
              <option value="espeak">eSpeak-NG</option>
            </select>
          </div>

          <div className="form-field">
            <label htmlFor="tts-speed">Speaking Speed: {speed.toFixed(2)}x</label>
            <input
              id="tts-speed"
              type="range"
              min={0.75}
              max={1.5}
              step={0.05}
              value={speed}
              onChange={(e) => setSpeed(Number(e.target.value))}
            />
          </div>

          <div className="form-field">
            <label htmlFor="tts-volume">Volume: {Math.round(volume * 100)}%</label>
            <input
              id="tts-volume"
              type="range"
              min={0.5}
              max={1.5}
              step={0.05}
              value={volume}
              onChange={(e) => setVolume(Number(e.target.value))}
            />
          </div>
        </div>

        <button
          className="btn btn-primary"
          onClick={() => void handleGenerate()}
          disabled={generating || !project.script_approved}
        >
          <Mic size={15} />
          {generating
            ? "Generating Local Voiceover..."
            : narration
            ? "Regenerate Narration"
            : "Generate Narration"}
        </button>
      </div>

      {narration && (
        <div className="card">
          <h2 className="section-title" style={{ display: "flex", alignItems: "center", gap: 8 }}>
            <Volume2 size={16} />
            Narration Preview
          </h2>
          <div className="muted" style={{ fontSize: 12, marginBottom: 12 }}>
            Engine: {narration.engine_used} • Voice: {narration.voice_id} • Duration:{" "}
            {narration.duration_sec.toFixed(2)}s • Size:{" "}
            {(narration.file_size_bytes / 1024).toFixed(1)} KB
          </div>

          <audio
            key={resolvedAudioSrc}
            controls
            src={resolvedAudioSrc}
            style={{ width: "100%", marginBottom: 16 }}
          />

          {narration.clips.length > 0 && (
            <>
              <div className="kv-label" style={{ marginBottom: 8 }}>
                Scene Audio Breakdown ({narration.clips.length} clips)
              </div>
              <div className="project-list">
                {narration.clips.map((clip) => (
                  <div
                    key={clip.scene_index}
                    className="kv-item"
                    style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}
                  >
                    <span>
                      <strong>Scene {clip.scene_index}:</strong> {clip.section_name}
                    </span>
                    <span className="badge">{clip.duration_sec.toFixed(2)}s</span>
                  </div>
                ))}
              </div>
            </>
          )}
        </div>
      )}
    </div>
  );
}
