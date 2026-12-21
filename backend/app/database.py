"""SQLite database initialization and connection management."""

from contextlib import contextmanager
from pathlib import Path
import sqlite3
from typing import Iterator

from app.config import settings

SCHEMA_SQL = """
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS projects (
    id TEXT PRIMARY KEY,
    topic TEXT NOT NULL,
    format TEXT NOT NULL CHECK (format IN ('shorts', 'long_form')),
    target_duration_sec INTEGER NOT NULL,
    language TEXT NOT NULL DEFAULT 'en',
    narration_voice TEXT NOT NULL DEFAULT 'af_heart',
    visual_style TEXT NOT NULL DEFAULT 'documentary',
    target_audience TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'draft',
    script_approved INTEGER NOT NULL DEFAULT 0,
    workspace_path TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS research_sources (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    url TEXT NOT NULL,
    title TEXT NOT NULL,
    publisher TEXT DEFAULT '',
    published_at TEXT DEFAULT '',
    summary TEXT DEFAULT '',
    raw_excerpt TEXT DEFAULT '',
    attribution TEXT DEFAULT '',
    license_info TEXT DEFAULT '',
    reliability_status TEXT NOT NULL DEFAULT 'unverified',
    created_at TEXT NOT NULL,
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS script_versions (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    version_number INTEGER NOT NULL,
    title TEXT NOT NULL,
    sections_json TEXT NOT NULL,
    full_text TEXT NOT NULL,
    model_used TEXT DEFAULT '',
    is_approved INTEGER NOT NULL DEFAULT 0,
    approved_at TEXT DEFAULT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS narration_settings (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL UNIQUE,
    voice_id TEXT NOT NULL,
    engine TEXT NOT NULL DEFAULT 'kokoro',
    speed REAL NOT NULL DEFAULT 1.0,
    volume REAL NOT NULL DEFAULT 1.0,
    audio_path TEXT DEFAULT '',
    duration_sec REAL DEFAULT 0.0,
    updated_at TEXT NOT NULL,
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS scenes (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    scene_index INTEGER NOT NULL,
    section_name TEXT NOT NULL DEFAULT '',
    narration_text TEXT NOT NULL,
    visual_description TEXT NOT NULL DEFAULT '',
    duration_sec REAL NOT NULL DEFAULT 0.0,
    caption_text TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS media_references (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    scene_id TEXT DEFAULT NULL,
    source_provider TEXT NOT NULL,
    source_url TEXT NOT NULL,
    local_path TEXT DEFAULT '',
    media_type TEXT NOT NULL CHECK (media_type IN ('image', 'video', 'audio', 'graphic')),
    author TEXT DEFAULT '',
    license_name TEXT DEFAULT '',
    license_url TEXT DEFAULT '',
    attribution_text TEXT DEFAULT '',
    created_at TEXT NOT NULL,
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE,
    FOREIGN KEY (scene_id) REFERENCES scenes(id) ON DELETE SET NULL
);

CREATE TABLE IF NOT EXISTS render_settings (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL UNIQUE,
    resolution TEXT NOT NULL,
    fps INTEGER NOT NULL DEFAULT 30,
    aspect_ratio TEXT NOT NULL,
    caption_style TEXT NOT NULL DEFAULT 'bold_clean',
    bg_music_path TEXT DEFAULT '',
    bg_music_volume REAL NOT NULL DEFAULT 0.15,
    output_path TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'not_started',
    updated_at TEXT NOT NULL,
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS export_history (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL,
    export_dir TEXT NOT NULL,
    video_path TEXT DEFAULT '',
    thumbnail_path TEXT DEFAULT '',
    metadata_json TEXT NOT NULL DEFAULT '{}',
    quality_checks_json TEXT NOT NULL DEFAULT '{}',
    exported_at TEXT NOT NULL,
    FOREIGN KEY (project_id) REFERENCES projects(id) ON DELETE CASCADE
);

CREATE INDEX IF NOT EXISTS idx_research_project ON research_sources(project_id);
CREATE INDEX IF NOT EXISTS idx_scripts_project ON script_versions(project_id);
CREATE INDEX IF NOT EXISTS idx_scenes_project ON scenes(project_id);
CREATE INDEX IF NOT EXISTS idx_media_project ON media_references(project_id);
CREATE INDEX IF NOT EXISTS idx_exports_project ON export_history(project_id);
"""


def get_db_path() -> Path:
    settings.ensure_directories()
    return settings.db_path


def init_db(db_path: Path | None = None) -> Path:
    path = db_path or get_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path))
    try:
        conn.executescript(SCHEMA_SQL)
        conn.commit()
    finally:
        conn.close()
    return path


@contextmanager
def get_connection(db_path: Path | None = None) -> Iterator[sqlite3.Connection]:
    path = db_path or get_db_path()
    conn = sqlite3.connect(str(path))
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()
