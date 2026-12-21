"""Project lifecycle management and predictable workspace storage."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import shutil
import sqlite3
import uuid

from app.config import settings
from app.database import get_connection
from app.models import DashboardStats, ProjectCreate, ProjectResponse, ProjectUpdate


PROJECT_SUBFOLDERS = (
    "research",
    "scripts",
    "audio",
    "media",
    "captions",
    "thumbnails",
    "renders",
    "exports",
)


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _create_workspace_folders(project_id: str) -> Path:
    settings.ensure_directories()
    project_root = settings.projects_dir / project_id
    project_root.mkdir(parents=True, exist_ok=True)
    for folder in PROJECT_SUBFOLDERS:
        (project_root / folder).mkdir(parents=True, exist_ok=True)
    return project_root


def _row_to_project(row: sqlite3.Row) -> ProjectResponse:
    workspace = Path(row["workspace_path"])
    existing_folders = [
        folder for folder in PROJECT_SUBFOLDERS if (workspace / folder).is_dir()
    ]
    return ProjectResponse(
        id=row["id"],
        topic=row["topic"],
        format=row["format"],
        target_duration_sec=row["target_duration_sec"],
        language=row["language"],
        narration_voice=row["narration_voice"],
        visual_style=row["visual_style"],
        target_audience=row["target_audience"] or "",
        status=row["status"],
        script_approved=bool(row["script_approved"]),
        workspace_path=row["workspace_path"],
        folders=existing_folders,
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def create_project(payload: ProjectCreate) -> ProjectResponse:
    project_id = f"proj_{uuid.uuid4().hex[:12]}"
    now = _utc_now()
    workspace_path = _create_workspace_folders(project_id)

    resolution = "1080x1920" if payload.format == "shorts" else "1920x1080"
    aspect_ratio = "9:16" if payload.format == "shorts" else "16:9"

    with get_connection() as conn:
        conn.execute(
            """
            INSERT INTO projects (
                id, topic, format, target_duration_sec, language,
                narration_voice, visual_style, target_audience,
                status, script_approved, workspace_path, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'draft', 0, ?, ?, ?)
            """,
            (
                project_id,
                payload.topic.strip(),
                payload.format,
                payload.target_duration_sec,
                payload.language.strip(),
                payload.narration_voice.strip(),
                payload.visual_style.strip(),
                payload.target_audience.strip(),
                str(workspace_path),
                now,
                now,
            ),
        )
        conn.execute(
            """
            INSERT INTO narration_settings (
                id, project_id, voice_id, engine, speed, volume, updated_at
            ) VALUES (?, ?, ?, 'kokoro', 1.0, 1.0, ?)
            """,
            (f"nar_{uuid.uuid4().hex[:10]}", project_id, payload.narration_voice.strip(), now),
        )
        conn.execute(
            """
            INSERT INTO render_settings (
                id, project_id, resolution, fps, aspect_ratio, caption_style, updated_at
            ) VALUES (?, ?, ?, 30, ?, 'bold_clean', ?)
            """,
            (f"ren_{uuid.uuid4().hex[:10]}", project_id, resolution, aspect_ratio, now),
        )
        row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    return _row_to_project(row)


def list_projects() -> list[ProjectResponse]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM projects ORDER BY updated_at DESC"
        ).fetchall()
    return [_row_to_project(row) for row in rows]


def get_project(project_id: str) -> ProjectResponse | None:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM projects WHERE id = ?", (project_id,)
        ).fetchone()
    return _row_to_project(row) if row else None


def update_project(project_id: str, payload: ProjectUpdate) -> ProjectResponse | None:
    updates = payload.model_dump(exclude_none=True)
    if not updates:
        return get_project(project_id)

    now = _utc_now()
    updates["updated_at"] = now
    set_clause = ", ".join(f"{col} = ?" for col in updates.keys())
    values = list(updates.values()) + [project_id]

    with get_connection() as conn:
        cursor = conn.execute(
            f"UPDATE projects SET {set_clause} WHERE id = ?", values
        )
        if cursor.rowcount == 0:
            return None
        row = conn.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
    return _row_to_project(row)


def delete_project(project_id: str) -> bool:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT workspace_path FROM projects WHERE id = ?", (project_id,)
        ).fetchone()
        if not row:
            return False
        workspace = Path(row["workspace_path"])
        conn.execute("DELETE FROM projects WHERE id = ?", (project_id,))

    if workspace.exists() and workspace.is_dir():
        try:
            workspace_resolved = workspace.resolve()
            projects_root_resolved = settings.projects_dir.resolve()
            if projects_root_resolved in workspace_resolved.parents:
                shutil.rmtree(workspace_resolved)
        except OSError:
            pass
    return True


def get_dashboard_stats() -> DashboardStats:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT status, COUNT(*) as cnt FROM projects GROUP BY status"
        ).fetchall()
    counts = {row["status"]: row["cnt"] for row in rows}
    total = sum(counts.values())
    completed = counts.get("completed", 0)
    drafts = counts.get("draft", 0)
    in_progress = total - completed - drafts - counts.get("failed", 0)
    return DashboardStats(
        total_projects=total,
        completed_videos=completed,
        draft_projects=drafts,
        in_progress_projects=max(0, in_progress),
    )
