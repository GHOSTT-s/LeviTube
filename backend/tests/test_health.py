"""Tests for health and system specification endpoints."""

from pathlib import Path
from fastapi.testclient import TestClient

from app.config import settings
from app.database import init_db
from app.main import app


def test_health_endpoint(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(settings, "data_dir", tmp_path / "data")
    monkeypatch.setattr(settings, "projects_dir", tmp_path / "projects")
    init_db()

    with TestClient(app) as client:
        response = client.get("/api/health")
        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "ok"
        assert body["database_ok"] is True
        assert body["app"] == "LeviTube Backend"
        assert isinstance(body["disk_free_gb"], float)


def test_system_specs_endpoint(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(settings, "data_dir", tmp_path / "data")
    monkeypatch.setattr(settings, "projects_dir", tmp_path / "projects")
    init_db()

    with TestClient(app) as client:
        response = client.get("/api/system/specs")
        assert response.status_code == 200
        body = response.json()
        assert body["ram_total_gb"] > 0
        assert body["disk_total_gb"] > 0
        assert body["cpu_cores_logical"] >= 1
        assert len(body["recommended_models"]) >= 1
