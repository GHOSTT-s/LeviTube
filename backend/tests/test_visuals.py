"""Tests for Phase 5: visual_engine open-license filtering, graphic fallback, attribution, and serving."""

from pathlib import Path
from fastapi.testclient import TestClient
from PIL import Image

from app.config import settings
from app.database import init_db
from app.main import app
from app.modules import ai_engine, research_engine, visual_engine
from app.modules.source_manager import RawSourceCandidate


def test_open_license_filtering() -> None:
    assert visual_engine.is_permitted_license("CC0") is True
    assert visual_engine.is_permitted_license("Public domain") is True
    assert visual_engine.is_permitted_license("CC BY 4.0") is True
    assert visual_engine.is_permitted_license("CC BY-SA 4.0") is True
    assert visual_engine.is_permitted_license("CC BY-NC 4.0") is False
    assert visual_engine.is_permitted_license("CC BY-ND 4.0") is False
    assert visual_engine.is_permitted_license("All rights reserved") is False
    assert visual_engine.is_permitted_license("") is False


def test_visuals_approval_gate_fallback_and_serving(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(settings, "data_dir", tmp_path / "data")
    monkeypatch.setattr(settings, "projects_dir", tmp_path / "projects")
    init_db()

    fake_source = RawSourceCandidate(
        url="https://en.wikipedia.org/wiki/Aurora",
        title="Aurora",
        publisher="Wikipedia",
        published_at="2026-01-01",
        summary="Natural light display in Earth's sky.",
        raw_excerpt="An aurora is a natural light display in Earth's sky, predominantly seen in high-latitude regions around the Arctic and Antarctic.",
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
    monkeypatch.setattr(visual_engine, "search_wikimedia_commons", lambda query, limit=4, client=None: ([], []))
    monkeypatch.setattr(visual_engine, "search_openverse", lambda query, limit=4, client=None: ([], []))

    with TestClient(app) as client:
        pid = client.post("/api/projects", json={"topic": "Northern Lights", "format": "shorts"}).json()["id"]
        brief = client.post(f"/api/projects/{pid}/research", json={"providers": ["wikipedia"], "max_sources": 2}).json()
        src_id = brief["sources"][0]["id"]

        monkeypatch.setattr(
            ai_engine,
            "generate_json",
            lambda **kwargs: {
                "title": "Why the Sky Glows Green at the Poles",
                "sections": [
                    {
                        "kind": "hook",
                        "heading": "Solar Particles",
                        "narration": "Charged particles from the Sun slam into Earth's upper atmosphere.",
                        "visual_description": "Green aurora curtains over Arctic night sky.",
                        "estimated_duration_sec": 6,
                        "source_ids": [src_id],
                    },
                    {
                        "kind": "conclusion",
                        "heading": "Magnetic Shield",
                        "narration": "Earth's magnetic field funnels those particles straight to the poles.",
                        "visual_description": "Diagram of Earth magnetosphere.",
                        "estimated_duration_sec": 6,
                        "source_ids": [src_id],
                    },
                ],
            },
        )
        sid = client.post(f"/api/projects/{pid}/scripts/generate", json={"model": "qwen2.5:3b"}).json()["id"]

        # Blocked before script approval
        blocked = client.post(f"/api/projects/{pid}/visuals/source", json={"providers": ["wikimedia"]})
        assert blocked.status_code == 403

        # Approve script
        assert client.post(f"/api/projects/{pid}/scripts/{sid}/approve").status_code == 200

        # Source visuals (falls back cleanly to 1080x1920 Shorts Pillow graphics)
        res = client.post(
            f"/api/projects/{pid}/visuals/source",
            json={"providers": ["wikimedia", "openverse"], "fallback_to_graphic": True},
        )
        assert res.status_code == 201
        collection = res.json()
        assert len(collection["assets"]) == 2
        assert Path(collection["attribution_file"]).is_file()

        first = collection["assets"][0]
        assert first["media_type"] == "graphic"
        with Image.open(first["local_path"]) as img:
            assert img.size == (1080, 1920)

        # File serving endpoint
        file_resp = client.get(first["preview_url"])
        assert file_resp.status_code == 200
        assert file_resp.headers["content-type"] == "image/png"

        # Replace individual scene visual
        rep = client.post(
            f"/api/projects/{pid}/visuals/scenes/{first['scene_id']}/replace",
            json={"query": "aurora borealis", "providers": ["wikimedia"], "force_graphic": True},
        )
        assert rep.status_code == 200
        assert rep.json()["media_type"] == "graphic"
