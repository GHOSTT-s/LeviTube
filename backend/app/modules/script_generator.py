"""Format-aware script generation grounded in project research sources."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from typing import Any
import uuid

from app.database import get_connection
from app.models import (
    ProjectResponse,
    ResearchSourceResponse,
    ScriptSection,
    ScriptVersionResponse,
)
from app.modules import ai_engine, project_manager, source_manager

VALID_KINDS = {"hook", "intro", "section", "transition", "conclusion"}


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _build_prompts(
    project: ProjectResponse,
    sources: list[ResearchSourceResponse],
    extra_instructions: str = "",
) -> tuple[str, str]:
    is_shorts = project.format == "shorts"
    target_words = max(45, int(project.target_duration_sec * (2.5 if is_shorts else 2.3)))

    format_rules = (
        "Format: YouTube Shorts (vertical 9:16). Structure with 4-6 fast-paced sections: "
        "a strong opening 'hook' (first 3-5 seconds), concise explanatory 'section' beats with brisk visual changes, "
        "and a punchy 'conclusion'. Keep sentences short and spoken-word friendly."
        if is_shorts
        else "Format: YouTube Long-Form (landscape 16:9). Structure with a compelling 'hook', an 'intro', "
        "3-6 detailed 'section' chapters separated by brief 'transition' cues where natural, and a clear 'conclusion'."
    )

    system_prompt = (
        "You are an expert faceless YouTube documentary scriptwriter. "
        "You MUST return valid JSON only, matching the exact schema requested. "
        "GROUNDING RULE: Base factual statements ONLY on the provided research sources. "
        "Do NOT invent statistics, dates, quotes, or source IDs. "
        "Every section that states a fact must cite one or more exact `source_ids` from the provided list."
    )

    sources_block = "\n\n".join(
        f"[{src.id}] Title: {src.title}\nPublisher: {src.publisher}\nURL: {src.url}\n"
        f"Excerpt: {src.raw_excerpt[:1000] or src.summary}"
        for src in sources
    )

    audience_line = (
        f"Target audience: {project.target_audience}\n" if project.target_audience else ""
    )
    extra_line = f"Additional instructions: {extra_instructions.strip()}\n" if extra_instructions.strip() else ""

    user_prompt = (
        f"Topic: {project.topic}\n"
        f"{format_rules}\n"
        f"Target duration: {project.target_duration_sec} seconds (~{target_words} spoken words).\n"
        f"Language: {project.language}\n"
        f"Visual style: {project.visual_style}\n"
        f"{audience_line}"
        f"{extra_line}\n"
        f"RESEARCH SOURCES:\n{sources_block}\n\n"
        "Return a JSON object with this exact shape:\n"
        "{\n"
        '  "title": "Compelling video title",\n'
        '  "sections": [\n'
        "    {\n"
        '      "kind": "hook | intro | section | transition | conclusion",\n'
        '      "heading": "Short section heading",\n'
        '      "narration": "Exact spoken voiceover text",\n'
        '      "visual_description": "Concrete free stock/archival visual or graphic to show",\n'
        '      "estimated_duration_sec": 12,\n'
        '      "source_ids": ["src_1_..."]\n'
        "    }\n"
        "  ]\n"
        "}\n"
    )
    return system_prompt, user_prompt


def _parse_sections(
    project_id: str, raw_sections: Any
) -> tuple[list[ScriptSection], list[str]]:
    if not isinstance(raw_sections, list) or not raw_sections:
        raise ai_engine.AIEngineError("Generated script did not contain any sections.")

    sections: list[ScriptSection] = []
    unverified_all: list[str] = []

    for idx, item in enumerate(raw_sections, start=1):
        if not isinstance(item, dict):
            continue
        narration = str(item.get("narration", "")).strip()
        if not narration:
            continue
        raw_kind = str(item.get("kind", "section")).strip().lower()
        kind = raw_kind if raw_kind in VALID_KINDS else "section"
        heading = str(item.get("heading", f"Section {idx}")).strip() or f"Section {idx}"
        visual = str(item.get("visual_description", "")).strip() or f"Visual illustrating {heading}"
        try:
            est_sec = max(2, int(item.get("estimated_duration_sec", 0)))
        except (TypeError, ValueError):
            est_sec = max(3, int(len(narration.split()) / 2.4))

        raw_cites = item.get("source_ids", [])
        cited_list = [str(c).strip() for c in raw_cites] if isinstance(raw_cites, list) else []
        valid_ids, invalid_ids = source_manager.validate_source_ids(project_id, cited_list)
        for bad in invalid_ids:
            if bad not in unverified_all:
                unverified_all.append(bad)

        sections.append(
            ScriptSection(
                id=f"sec_{idx}_{uuid.uuid4().hex[:6]}",
                kind=kind,  # type: ignore[arg-type]
                heading=heading,
                narration=narration,
                visual_description=visual,
                estimated_duration_sec=est_sec,
                source_ids=valid_ids,
            )
        )

    if not sections:
        raise ai_engine.AIEngineError("Generated script sections had no narration text.")
    return sections, unverified_all


def _compose_full_text(sections: list[ScriptSection]) -> str:
    return "\n\n".join(
        f"[{sec.kind.upper()}] {sec.heading}\n{sec.narration}" for sec in sections
    )


def _row_to_script(
    row: sqlite3.Row, unverified_citations: list[str] | None = None
) -> ScriptVersionResponse:
    raw_sections = json.loads(row["sections_json"])
    sections = [ScriptSection.model_validate(item) for item in raw_sections]
    return ScriptVersionResponse(
        id=row["id"],
        project_id=row["project_id"],
        version_number=row["version_number"],
        title=row["title"],
        sections=sections,
        full_text=row["full_text"],
        model_used=row["model_used"] or "",
        is_approved=bool(row["is_approved"]),
        approved_at=row["approved_at"],
        created_at=row["created_at"],
        unverified_citations=unverified_citations or [],
    )


def _sync_scenes(conn: sqlite3.Connection, project_id: str, sections: list[ScriptSection], now: str) -> None:
    conn.execute("DELETE FROM scenes WHERE project_id = ?", (project_id,))
    for idx, sec in enumerate(sections, start=1):
        conn.execute(
            """
            INSERT INTO scenes (
                id, project_id, scene_index, section_name, narration_text,
                visual_description, duration_sec, caption_text, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                f"scn_{idx}_{uuid.uuid4().hex[:6]}",
                project_id,
                idx,
                sec.heading,
                sec.narration,
                sec.visual_description,
                float(sec.estimated_duration_sec),
                sec.narration,
                now,
            ),
        )


def generate_script(
    project_id: str,
    model: str | None = None,
    extra_instructions: str = "",
) -> ScriptVersionResponse:
    project = project_manager.get_project(project_id)
    if not project:
        raise ValueError(f"Project not found: {project_id}")

    sources = source_manager.list_sources(project_id)
    if not sources:
        raise ValueError(
            "Run online research before generating a script so claims are grounded in verified sources."
        )

    selected_model = ai_engine.ensure_model_available(model)

    now = _utc_now()
    with get_connection() as conn:
        conn.execute(
            "UPDATE projects SET status = 'scripting', updated_at = ? WHERE id = ?",
            (now, project_id),
        )

    system_prompt, user_prompt = _build_prompts(project, sources, extra_instructions)
    try:
        generated = ai_engine.generate_json(
            model=selected_model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
        )
        sections, unverified = _parse_sections(project_id, generated.get("sections"))
    except Exception:
        with get_connection() as conn:
            conn.execute(
                "UPDATE projects SET status = 'researched', updated_at = ? WHERE id = ?",
                (_utc_now(), project_id),
            )
        raise

    title = str(generated.get("title", "")).strip() or project.topic
    full_text = _compose_full_text(sections)
    script_id = f"scr_{uuid.uuid4().hex[:10]}"
    now = _utc_now()

    with get_connection() as conn:
        row_ver = conn.execute(
            "SELECT COALESCE(MAX(version_number), 0) AS max_ver FROM script_versions WHERE project_id = ?",
            (project_id,),
        ).fetchone()
        version_number = int(row_ver["max_ver"]) + 1

        conn.execute(
            """
            INSERT INTO script_versions (
                id, project_id, version_number, title, sections_json,
                full_text, model_used, is_approved, approved_at, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 0, NULL, ?)
            """,
            (
                script_id,
                project_id,
                version_number,
                title,
                json.dumps([s.model_dump() for s in sections], indent=2),
                full_text,
                selected_model,
                now,
            ),
        )
        _sync_scenes(conn, project_id, sections, now)
        conn.execute(
            """
            UPDATE projects
            SET status = 'script_review', script_approved = 0, updated_at = ?
            WHERE id = ?
            """,
            (now, project_id),
        )
        row = conn.execute("SELECT * FROM script_versions WHERE id = ?", (script_id,)).fetchone()

    script_resp = _row_to_script(row, unverified_citations=unverified)
    script_path = Path(project.workspace_path) / "scripts" / f"script_v{version_number}.json"
    script_path.parent.mkdir(parents=True, exist_ok=True)
    script_path.write_text(script_resp.model_dump_json(indent=2), encoding="utf-8")
    return script_resp


def list_scripts(project_id: str) -> list[ScriptVersionResponse]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM script_versions WHERE project_id = ? ORDER BY version_number DESC",
            (project_id,),
        ).fetchall()
    return [_row_to_script(row) for row in rows]


def get_latest_script(project_id: str) -> ScriptVersionResponse | None:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT * FROM script_versions WHERE project_id = ? ORDER BY version_number DESC LIMIT 1",
            (project_id,),
        ).fetchone()
    return _row_to_script(row) if row else None
