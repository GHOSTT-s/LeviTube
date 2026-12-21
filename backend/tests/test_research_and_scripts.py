"""Tests for Phase 2: source_manager, research_engine, ai_engine, and script_generator."""

from pathlib import Path
from fastapi.testclient import TestClient

from app.config import settings
from app.database import get_connection, init_db
from app.main import app
from app.modules import ai_engine, research_engine, source_manager
from app.modules.source_manager import RawSourceCandidate


def _setup_env(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(settings, "data_dir", tmp_path / "data")
    monkeypatch.setattr(settings, "projects_dir", tmp_path / "projects")
    init_db()


def test_source_deduplication_and_reliability() -> None:
    candidates = [
        RawSourceCandidate(
            url="https://en.wikipedia.org/wiki/Hydrothermal_vent?utm_source=test",
            title="Hydrothermal vent",
            publisher="Wikipedia",
            published_at="2026-01-01",
            summary="A fissure on the seafloor.",
            raw_excerpt="A hydrothermal vent is a fissure on the seafloor from which geothermally heated water discharges into the deep ocean.",
            attribution="Wikipedia",
            license_info="CC BY-SA 4.0",
            http_ok=True,
        ),
        RawSourceCandidate(
            url="https://www.en.wikipedia.org/wiki/Hydrothermal_vent/",
            title="Hydrothermal vent",
            publisher="Wikipedia",
            published_at="2026-01-01",
            summary="Duplicate entry",
            raw_excerpt="Duplicate excerpt text.",
            attribution="Wikipedia",
            license_info="CC BY-SA 4.0",
            http_ok=True,
        ),
        RawSourceCandidate(
            url="https://example.org/broken-article",
            title="Broken article",
            publisher="example.org",
            published_at="",
            summary="Unavailable",
            raw_excerpt="Short",
            attribution="example.org",
            license_info="Publisher terms",
            http_ok=False,
        ),
    ]
    deduped = source_manager.deduplicate_candidates(candidates)
    assert len(deduped) == 2
    assert source_manager.assess_reliability(deduped[0].url, len(deduped[0].raw_excerpt), True) == "verified"
    assert source_manager.assess_reliability(deduped[1].url, len(deduped[1].raw_excerpt), False) == "unavailable"


def test_research_and_script_generation_pipeline(tmp_path: Path, monkeypatch) -> None:
    _setup_env(tmp_path, monkeypatch)

    fake_wiki = [
        RawSourceCandidate(
            url="https://en.wikipedia.org/wiki/Hydrothermal_vent",
            title="Hydrothermal vent",
            publisher="Wikipedia",
            published_at="2026-05-01T00:00:00Z",
            summary="Geothermally heated seafloor fissures supporting chemosynthetic life.",
            raw_excerpt=(
                "A hydrothermal vent is a fissure on the seafloor from which geothermally heated water discharges. "
                "Chemosynthetic bacteria form the base of the food chain around deep-sea vents without sunlight."
            ),
            attribution='"Hydrothermal vent" — Wikipedia contributors',
            license_info="CC BY-SA 4.0",
            http_ok=True,
        )
    ]

    monkeypatch.setattr(
        research_engine,
        "search_wikipedia",
        lambda topic, limit, language="en", client=None: (fake_wiki, []),
    )
    monkeypatch.setattr(
        research_engine,
        "search_duckduckgo",
        lambda topic, limit, client=None: ([], []),
    )

    with TestClient(app) as client:
        project = client.post(
            "/api/projects",
            json={"topic": "How hydrothermal vents sustain life", "format": "shorts", "target_duration_sec": 60},
        ).json()
        pid = project["id"]

        # Script generation must fail before research exists
        no_res_resp = client.post(f"/api/projects/{pid}/scripts/generate", json={})
        assert no_res_resp.status_code == 400

        # Run research
        brief_resp = client.post(
            f"/api/projects/{pid}/research",
            json={"providers": ["wikipedia"], "max_sources": 4},
        )
        assert brief_resp.status_code == 200
        brief = brief_resp.json()
        assert len(brief["sources"]) == 1
        real_source_id = brief["sources"][0]["id"]
        assert (Path(project["workspace_path"]) / "research" / "research_brief.json").is_file()

        # Verify project moved to researched
        assert client.get(f"/api/projects/{pid}").json()["status"] == "researched"

        # Mock Ollama for grounded script generation (including a fabricated citation to test validation)
        monkeypatch.setattr(ai_engine, "ensure_model_available", lambda model=None, base_url=None: "qwen2.5:3b")
        monkeypatch.setattr(
            ai_engine,
            "generate_json",
            lambda **kwargs: {
                "title": "Life Without Sunlight: Deep Sea Vents",
                "sections": [
                    {
                        "kind": "hook",
                        "heading": "Opening Hook",
                        "narration": "Miles beneath the ocean, entire ecosystems thrive without a single ray of sunlight.",
                        "visual_description": "Dark abyssal ocean floor with glowing hydrothermal plume.",
                        "estimated_duration_sec": 6,
                        "source_ids": [real_source_id, "src_fabricated_999"],
                    },
                    {
                        "kind": "conclusion",
                        "heading": "Takeaway",
                        "narration": "Chemosynthetic bacteria turn Earth's internal heat into life itself.",
                        "visual_description": "Microscopic graphic of chemosynthesis near mineral chimney.",
                        "estimated_duration_sec": 8,
                        "source_ids": [real_source_id],
                    },
                ],
            },
        )

        script_resp = client.post(
            f"/api/projects/{pid}/scripts/generate",
            json={"model": "qwen2.5:3b"},
        )
        assert script_resp.status_code == 201
        script = script_resp.json()
        assert script["version_number"] == 1
        assert script["model_used"] == "qwen2.5:3b"
        assert script["is_approved"] is False
        assert script["unverified_citations"] == ["src_fabricated_999"]
        assert script["sections"][0]["source_ids"] == [real_source_id]
        assert (Path(project["workspace_path"]) / "scripts" / "script_v1.json").is_file()

        # Scenes synced in SQLite
        with get_connection() as conn:
            scene_count = conn.execute(
                "SELECT COUNT(*) AS cnt FROM scenes WHERE project_id = ?", (pid,)
            ).fetchone()["cnt"]
        assert scene_count == 2

        # Project moved to script_review and remains unapproved
        updated = client.get(f"/api/projects/{pid}").json()
        assert updated["status"] == "script_review"
        assert updated["script_approved"] is False


def test_script_generation_returns_503_when_ollama_offline(tmp_path: Path, monkeypatch) -> None:
    _setup_env(tmp_path, monkeypatch)
    monkeypatch.setattr(
        research_engine,
        "search_wikipedia",
        lambda topic, limit, language="en", client=None: (
            [
                RawSourceCandidate(
                    url="https://en.wikipedia.org/wiki/Black_hole",
                    title="Black hole",
                    publisher="Wikipedia",
                    published_at="",
                    summary="Region of spacetime with extreme gravity.",
                    raw_excerpt="A black hole is a region of spacetime where gravity is so strong that nothing, including light, can escape.",
                    attribution="Wikipedia",
                    license_info="CC BY-SA 4.0",
                    http_ok=True,
                )
            ],
            [],
        ),
    )

    with TestClient(app) as client:
        pid = client.post("/api/projects", json={"topic": "Black holes", "format": "shorts"}).json()["id"]
        client.post(f"/api/projects/{pid}/research", json={"providers": ["wikipedia"], "max_sources": 2})

        def _offline(model=None, base_url=None):
            raise ai_engine.AIEngineError("Cannot connect to Ollama at http://127.0.0.1:11434.")

        monkeypatch.setattr(ai_engine, "ensure_model_available", _offline)
        resp = client.post(f"/api/projects/{pid}/scripts/generate", json={})
        assert resp.status_code == 503
        assert "Ollama" in resp.json()["detail"]
