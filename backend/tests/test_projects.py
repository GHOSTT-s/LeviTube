"""Tests for project CRUD, SQLite persistence, and workspace folder scaffolding."""

from pathlib import Path
from fastapi.testclient import TestClient

from app.config import settings
from app.database import init_db
from app.main import app
from app.modules.project_manager import PROJECT_SUBFOLDERS


def test_project_lifecycle_and_workspace_folders(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(settings, "data_dir", tmp_path / "data")
    monkeypatch.setattr(settings, "projects_dir", tmp_path / "projects")
    init_db()

    with TestClient(app) as client:
        # Initially empty
        stats = client.get("/api/projects/stats").json()
        assert stats["total_projects"] == 0

        # Create a Shorts project
        create_resp = client.post(
            "/api/projects",
            json={
                "topic": "How deep sea vents work",
                "format": "shorts",
                "target_duration_sec": 60,
                "language": "en",
                "narration_voice": "af_heart",
                "visual_style": "documentary",
                "target_audience": "science enthusiasts",
            },
        )
        assert create_resp.status_code == 201
        project = create_resp.json()
        project_id = project["id"]
        assert project["topic"] == "How deep sea vents work"
        assert project["format"] == "shorts"
        assert project["status"] == "draft"
        assert project["script_approved"] is False
        assert set(project["folders"]) == set(PROJECT_SUBFOLDERS)

        # Verify folders actually exist on disk
        workspace = Path(project["workspace_path"])
        for sub in PROJECT_SUBFOLDERS:
            assert (workspace / sub).is_dir()

        # List & get
        listed = client.get("/api/projects").json()
        assert len(listed) == 1
        assert listed[0]["id"] == project_id

        fetched = client.get(f"/api/projects/{project_id}").json()
        assert fetched["topic"] == "How deep sea vents work"

        # Update
        patched = client.patch(
            f"/api/projects/{project_id}",
            json={"topic": "How hydrothermal vents create life", "target_duration_sec": 75},
        )
        assert patched.status_code == 200
        assert patched.json()["topic"] == "How hydrothermal vents create life"
        assert patched.json()["target_duration_sec"] == 75

        # Stats
        stats = client.get("/api/projects/stats").json()
        assert stats["total_projects"] == 1
        assert stats["draft_projects"] == 1

        # Delete
        deleted = client.delete(f"/api/projects/{project_id}")
        assert deleted.status_code == 204
        assert not workspace.exists()
        assert client.get(f"/api/projects/{project_id}").status_code == 404
