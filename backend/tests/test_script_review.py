"""Tests for Phase 3: script_review (editing, section regeneration, approval gate)."""

from pathlib import Path
from fastapi.testclient import TestClient
import pytest

from app.config import settings
from app.database import init_db
from app.main import app
from app.modules import ai_engine, research_engine, script_review
from app.modules.source_manager import RawSourceCandidate


def _setup_project_with_script(client: TestClient, monkeypatch) -> tuple[str, str, str, list[dict]]:
    fake_source = RawSourceCandidate(
        url="https://en.wikipedia.org/wiki/James_Webb_Space_Telescope",
        title="James Webb Space Telescope",
        publisher="Wikipedia",
        published_at="2026-01-01",
        summary="Infrared space observatory launched in December 2021.",
        raw_excerpt="The James Webb Space Telescope is a space telescope designed primarily to conduct infrared astronomy from the Sun-Earth L2 point.",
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

    pid = client.post("/api/projects", json={"topic": "How JWST sees the early universe", "format": "long_form", "target_duration_sec": 300}).json()["id"]
    brief = client.post(f"/api/projects/{pid}/research", json={"providers": ["wikipedia"], "max_sources": 3}).json()
    src_id = brief["sources"][0]["id"]

    monkeypatch.setattr(
        ai_engine,
        "generate_json",
        lambda **kwargs: {
            "title": "How JWST Sees Back in Time",
            "sections": [
                {
                    "kind": "hook",
                    "heading": "Opening Hook",
                    "narration": "A gold-coated mirror a million miles away is capturing light from the first galaxies.",
                    "visual_description": "Golden hexagonal mirror segments in deep space.",
                    "estimated_duration_sec": 8,
                    "source_ids": [src_id],
                },
                {
                    "kind": "section",
                    "heading": "Infrared Astronomy",
                    "narration": "JWST observes primarily in infrared from the Sun-Earth L2 point.",
                    "visual_description": "Diagram of Sun-Earth L2 orbit and infrared spectrum.",
                    "estimated_duration_sec": 18,
                    "source_ids": [src_id],
                },
            ],
        },
    )
    script = client.post(f"/api/projects/{pid}/scripts/generate", json={"model": "qwen2.5:3b"}).json()
    return pid, script["id"], src_id, script["sections"]


def test_script_edit_regenerate_and_approval_gate(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(settings, "data_dir", tmp_path / "data")
    monkeypatch.setattr(settings, "projects_dir", tmp_path / "projects")
    init_db()

    with TestClient(app) as client:
        pid, sid, src_id, sections = _setup_project_with_script(client, monkeypatch)

        # Gate must block production before approval
        readiness = client.get(f"/api/projects/{pid}/production/readiness").json()
        assert readiness["ready_for_production"] is False
        with pytest.raises(script_review.ApprovalRequiredError):
            script_review.require_approved_script(pid)

        # Approve script -> gate unlocks
        approve_resp = client.post(f"/api/projects/{pid}/scripts/{sid}/approve")
        assert approve_resp.status_code == 200
        assert approve_resp.json()["is_approved"] is True
        assert approve_resp.json()["project_status"] == "script_approved"

        readiness = client.get(f"/api/projects/{pid}/production/readiness").json()
        assert readiness["ready_for_production"] is True
        assert readiness["approved_script_id"] == sid
        approved_script = script_review.require_approved_script(pid)
        assert approved_script.id == sid

        # Editing an approved script must reset approval so unreviewed edits cannot enter production
        edited_sections = [dict(s) for s in sections]
        edited_sections[0]["narration"] = "Edited opening hook narration."
        edited_sections[0]["source_ids"] = [src_id, "src_fake_000"]

        edit_resp = client.put(
            f"/api/projects/{pid}/scripts/{sid}",
            json={"title": "Edited JWST Title", "sections": edited_sections},
        )
        assert edit_resp.status_code == 200
        edited = edit_resp.json()
        assert edited["title"] == "Edited JWST Title"
        assert edited["is_approved"] is False
        assert edited["sections"][0]["narration"] == "Edited opening hook narration."
        assert edited["sections"][0]["source_ids"] == [src_id]
        assert edited["unverified_citations"] == ["src_fake_000"]

        assert client.get(f"/api/projects/{pid}/production/readiness").json()["ready_for_production"] is False

        # Regenerate a single section via Ollama
        target_sec_id = edited["sections"][1]["id"]
        monkeypatch.setattr(
            ai_engine,
            "generate_json",
            lambda **kwargs: {
                "heading": "Why Infrared Matters",
                "narration": "Because cosmic expansion stretches early starlight into infrared, JWST operates at L2.",
                "visual_description": "Redshift wave stretching animation.",
                "estimated_duration_sec": 15,
                "source_ids": [src_id],
            },
        )
        regen_resp = client.post(
            f"/api/projects/{pid}/scripts/{sid}/sections/{target_sec_id}/regenerate",
            json={"model": "qwen2.5:3b", "instructions": "Explain redshift concisely"},
        )
        assert regen_resp.status_code == 200
        regenerated = regen_resp.json()
        assert regenerated["sections"][0]["narration"] == "Edited opening hook narration."
        assert regenerated["sections"][1]["heading"] == "Why Infrared Matters"
        assert "redshift" not in regenerated["sections"][0]["narration"]

        # Re-approve and then reject
        assert client.post(f"/api/projects/{pid}/scripts/{sid}/approve").status_code == 200
        reject_resp = client.post(f"/api/projects/{pid}/scripts/{sid}/reject")
        assert reject_resp.status_code == 200
        assert reject_resp.json()["is_approved"] is False
        assert client.get(f"/api/projects/{pid}/production/readiness").json()["ready_for_production"] is False
