"""Tests for Phase 4: local TTS narration_engine, approval gate, FFmpeg normalization, and streaming."""

import math
from pathlib import Path
import struct
import wave

from fastapi.testclient import TestClient
import pytest

from app.config import settings
from app.database import get_connection, init_db
from app.main import app
from app.modules import ai_engine, narration_engine, research_engine
from app.modules.source_manager import RawSourceCandidate


def _write_tone_wav(path: Path, duration_sec: float = 1.0, sample_rate: int = 24000) -> None:
    n_frames = int(sample_rate * duration_sec)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for i in range(n_frames):
            sample = int(8000 * math.sin(2 * math.pi * 440.0 * i / sample_rate))
            frames.extend(struct.pack("<h", sample))
        wf.writeframes(bytes(frames))


def _create_project_and_script(client: TestClient, monkeypatch) -> tuple[str, str]:
    fake_source = RawSourceCandidate(
        url="https://en.wikipedia.org/wiki/Bioluminescence",
        title="Bioluminescence",
        publisher="Wikipedia",
        published_at="2026-01-01",
        summary="Production and emission of light by living organisms.",
        raw_excerpt="Bioluminescence is the production and emission of light by a living organism, widely occurring in marine vertebrates and invertebrates.",
        attribution="Wikipedia",
        license_info="CC BY-SA 4.0",
        http_ok=True,
    )
    monkeypatch.setattr(
        research_engine,
        "search_wikipedia",
        lambda topic, limit, language="en", client=None: ([fake_source], []),
    )
    monkeypatch.setattr(ai_engine, "ensure_model_available", lambda model=None, base_url=None: "qwen2.5:3b")

    pid = client.post("/api/projects", json={"topic": "Bioluminescence", "format": "shorts"}).json()["id"]
    brief = client.post(f"/api/projects/{pid}/research", json={"providers": ["wikipedia"], "max_sources": 2}).json()
    src_id = brief["sources"][0]["id"]

    monkeypatch.setattr(
        ai_engine,
        "generate_json",
        lambda **kwargs: {
            "title": "Why the Deep Ocean Glows",
            "sections": [
                {
                    "kind": "hook",
                    "heading": "Glowing Abyss",
                    "narration": "Most deep-sea creatures make their own light.",
                    "visual_description": "Bioluminescent jellyfish in dark ocean.",
                    "estimated_duration_sec": 4,
                    "source_ids": [src_id],
                },
                {
                    "kind": "conclusion",
                    "heading": "Chemical Light",
                    "narration": "Bioluminescence turns chemistry into living light.",
                    "visual_description": "Glowing plankton waves at night.",
                    "estimated_duration_sec": 4,
                    "source_ids": [src_id],
                },
            ],
        },
    )
    script = client.post(f"/api/projects/{pid}/scripts/generate", json={"model": "qwen2.5:3b"}).json()
    return pid, script["id"]


def test_narration_approval_gate_synthesis_and_audio_stream(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(settings, "data_dir", tmp_path / "data")
    monkeypatch.setattr(settings, "projects_dir", tmp_path / "projects")
    init_db()

    with TestClient(app) as client:
        # Voices list endpoint
        voices = client.get("/api/narration/voices").json()
        assert len(voices) >= 5

        pid, sid = _create_project_and_script(client, monkeypatch)

        # Must be blocked (403) before script approval
        blocked = client.post(
            f"/api/projects/{pid}/narration/generate",
            json={"voice_id": "af_heart", "engine": "auto", "speed": 1.0, "volume": 1.0},
        )
        assert blocked.status_code == 403

        # Approve script
        assert client.post(f"/api/projects/{pid}/scripts/{sid}/approve").status_code == 200

        # Mock TTS synthesizer to produce real 1.0s WAV tones and test real FFmpeg normalization & concat
        monkeypatch.setattr(narration_engine, "_resolve_engine", lambda req_eng, vid: "kokoro")
        monkeypatch.setattr(
            narration_engine,
            "_synthesize_clip",
            lambda text, voice_id, engine, out_wav: _write_tone_wav(out_wav, duration_sec=1.0),
        )

        gen_resp = client.post(
            f"/api/projects/{pid}/narration/generate",
            json={"voice_id": "af_heart", "engine": "auto", "speed": 1.25, "volume": 1.1},
        )
        assert gen_resp.status_code == 201
        data = gen_resp.json()
        assert data["engine_used"] == "kokoro"
        assert len(data["clips"]) == 2
        # Two 1.0s clips sped up by 1.25x (~0.8s each) + 0.35s pause ≈ 1.95s
        assert 1.5 <= data["duration_sec"] <= 2.3
        assert Path(data["audio_path"]).is_file()

        # Verify scene durations updated in SQLite
        with get_connection() as conn:
            rows = conn.execute(
                "SELECT duration_sec FROM scenes WHERE project_id = ? ORDER BY scene_index", (pid,)
            ).fetchall()
        assert len(rows) == 2
        assert all(0.6 <= r["duration_sec"] <= 1.0 for r in rows)

        # Stream audio endpoint
        audio_resp = client.get(f"/api/projects/{pid}/narration/audio")
        assert audio_resp.status_code == 200
        assert audio_resp.headers["content-type"].startswith("audio/wav")
        assert audio_resp.content[:4] == b"RIFF"


def test_validate_wav_rejects_corrupted_file(tmp_path: Path) -> None:
    bad_file = tmp_path / "broken.wav"
    bad_file.write_bytes(b"not-a-valid-wav-file" * 10)
    with pytest.raises(narration_engine.NarrationError):
        narration_engine.validate_wav(bad_file)
