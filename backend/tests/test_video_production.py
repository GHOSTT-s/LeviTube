"""Tests for Phase 6: caption_engine (SRT/ASS) and real FFmpeg video_engine + ffprobe validation."""

import math
from pathlib import Path
import struct
import wave

from fastapi.testclient import TestClient

from app.config import settings
from app.database import init_db
from app.main import app
from app.modules import ai_engine, caption_engine, narration_engine, research_engine, visual_engine
from app.modules.source_manager import RawSourceCandidate


def _write_tone_wav(path: Path, duration_sec: float = 1.0, sample_rate: int = 24000) -> None:
    n_frames = int(sample_rate * duration_sec)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(sample_rate)
        frames = bytearray()
        for i in range(n_frames):
            sample = int(6000 * math.sin(2 * math.pi * 330.0 * i / sample_rate))
            frames.extend(struct.pack("<h", sample))
        wf.writeframes(bytes(frames))


def test_caption_engine_srt_and_ass(tmp_path: Path) -> None:
    scenes = [
        {"duration_sec": 3.0, "narration_text": "Deep below the ocean surface lies a hidden world."},
        {"duration_sec": 2.5, "narration_text": "Thermal vents power entire ecosystems without sunlight."},
    ]
    srt_path, ass_path = caption_engine.generate_captions(
        tmp_path,
        scenes,
        is_shorts=True,
        width=1080,
        height=1920,
        style="shorts_bold",
    )
    assert srt_path.is_file()
    assert ass_path.is_file()
    assert "-->" in srt_path.read_text(encoding="utf-8")
    ass_text = ass_path.read_text(encoding="utf-8")
    assert "PlayResX: 1080" in ass_text
    assert "\\k" in ass_text


def test_real_ffmpeg_render_and_ffprobe_validation(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(settings, "data_dir", tmp_path / "data")
    monkeypatch.setattr(settings, "projects_dir", tmp_path / "projects")
    init_db()

    fake_source = RawSourceCandidate(
        url="https://en.wikipedia.org/wiki/Saturn",
        title="Saturn",
        publisher="Wikipedia",
        published_at="2026-01-01",
        summary="Sixth planet from the Sun, known for its rings.",
        raw_excerpt="Saturn is the sixth planet from the Sun and the second largest in the Solar System, famous for its icy ring system.",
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
    monkeypatch.setattr(narration_engine, "_resolve_engine", lambda req_eng, vid: "kokoro")
    monkeypatch.setattr(
        narration_engine,
        "_synthesize_clip",
        lambda text, voice_id, engine, out_wav: _write_tone_wav(out_wav, duration_sec=1.0),
    )
    monkeypatch.setattr(visual_engine, "search_wikimedia_commons", lambda query, limit=4, client=None: ([], []))
    monkeypatch.setattr(visual_engine, "search_openverse", lambda query, limit=4, client=None: ([], []))

    with TestClient(app) as client:
        project = client.post(
            "/api/projects",
            json={"topic": "Why Saturn Has Rings", "format": "shorts", "target_duration_sec": 30},
        ).json()
        pid = project["id"]
        brief = client.post(f"/api/projects/{pid}/research", json={"providers": ["wikipedia"], "max_sources": 2}).json()
        src_id = brief["sources"][0]["id"]

        monkeypatch.setattr(
            ai_engine,
            "generate_json",
            lambda **kwargs: {
                "title": "Why Saturn Has Rings",
                "sections": [
                    {
                        "kind": "hook",
                        "heading": "Icy Rings",
                        "narration": "Saturn's rings are made of billions of orbiting ice particles.",
                        "visual_description": "Saturn rings in deep space.",
                        "estimated_duration_sec": 3,
                        "source_ids": [src_id],
                    },
                    {
                        "kind": "conclusion",
                        "heading": "Cosmic Wonder",
                        "narration": "They span hundreds of thousands of kilometers yet remain razor thin.",
                        "visual_description": "Close-up of icy ring plane.",
                        "estimated_duration_sec": 3,
                        "source_ids": [src_id],
                    },
                ],
            },
        )
        sid = client.post(f"/api/projects/{pid}/scripts/generate", json={"model": "qwen2.5:3b"}).json()["id"]

        # Blocked before script approval
        assert client.post(f"/api/projects/{pid}/video/render", json={"preview_mode": True}).status_code == 403

        # Approve, generate narration, source visuals
        assert client.post(f"/api/projects/{pid}/scripts/{sid}/approve").status_code == 200
        assert client.post(f"/api/projects/{pid}/narration/generate", json={"voice_id": "af_heart"}).status_code == 201
        assert client.post(f"/api/projects/{pid}/visuals/source", json={"providers": ["wikimedia"]}).status_code == 201

        # Render fast 540x960 Shorts preview with burned-in ASS captions
        render_resp = client.post(
            f"/api/projects/{pid}/video/render",
            json={"caption_style": "shorts_bold", "fps": 24, "preview_mode": True},
        )
        assert render_resp.status_code == 201
        rendered = render_resp.json()
        assert rendered["validation"]["valid"] is True
        assert rendered["validation"]["width"] == 540
        assert rendered["validation"]["height"] == 960
        assert rendered["validation"]["aspect_ratio"] == "9:16"
        assert rendered["validation"]["has_video"] is True
        assert rendered["validation"]["has_audio"] is True
        assert rendered["validation"]["duration_sec"] >= 1.5
        assert Path(rendered["output_path"]).is_file()
        assert not (Path(project["workspace_path"]) / "renders" / "_tmp").exists()

        # Verify video streaming & caption download endpoints
        stream = client.get(f"/api/projects/{pid}/video/stream")
        assert stream.status_code == 200
        assert stream.headers["content-type"] == "video/mp4"
        assert client.get(f"/api/projects/{pid}/video/captions/srt").status_code == 200
        assert client.get(f"/api/projects/{pid}/video/captions/ass").status_code == 200
