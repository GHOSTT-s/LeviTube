"""Script review, inline editing, single-section regeneration, and production approval gate."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import uuid

from app.database import get_connection
from app.models import (
    ProductionReadinessResponse,
    ScriptApprovalResponse,
    ScriptSection,
    ScriptUpdateRequest,
    ScriptVersionResponse,
)
from app.modules import ai_engine, project_manager, script_generator, source_manager


class ApprovalRequiredError(PermissionError):
    """Raised when a production stage is attempted before script approval."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _get_script_row(project_id: str, script_id: str):
    with get_connection() as conn:
        return conn.execute(
            "SELECT * FROM script_versions WHERE id = ? AND project_id = ?",
            (script_id, project_id),
        ).fetchone()


def get_script(project_id: str, script_id: str) -> ScriptVersionResponse | None:
    row = _get_script_row(project_id, script_id)
    return script_generator._row_to_script(row) if row else None


def _persist_script_file(workspace_path: str, script: ScriptVersionResponse) -> None:
    script_path = Path(workspace_path) / "scripts" / f"script_v{script.version_number}.json"
    script_path.parent.mkdir(parents=True, exist_ok=True)
    script_path.write_text(script.model_dump_json(indent=2), encoding="utf-8")


def update_script(
    project_id: str, script_id: str, payload: ScriptUpdateRequest
) -> ScriptVersionResponse:
    project = project_manager.get_project(project_id)
    if not project:
        raise ValueError(f"Project not found: {project_id}")

    existing = _get_script_row(project_id, script_id)
    if not existing:
        raise ValueError(f"Script not found: {script_id}")

    validated_sections: list[ScriptSection] = []
    unverified_all: list[str] = []
    for idx, sec in enumerate(payload.sections, start=1):
        valid_ids, invalid_ids = source_manager.validate_source_ids(project_id, sec.source_ids)
        for bad in invalid_ids:
            if bad not in unverified_all:
                unverified_all.append(bad)
        sec_id = sec.id.strip() if sec.id.strip() else f"sec_{idx}_{uuid.uuid4().hex[:6]}"
        validated_sections.append(
            ScriptSection(
                id=sec_id,
                kind=sec.kind,
                heading=sec.heading.strip() or f"Section {idx}",
                narration=sec.narration.strip(),
                visual_description=sec.visual_description.strip(),
                estimated_duration_sec=max(1, int(sec.estimated_duration_sec)),
                source_ids=valid_ids,
            )
        )

    title = payload.title.strip()
    full_text = script_generator._compose_full_text(validated_sections)
    now = _utc_now()

    # Any edit resets approval so unreviewed text cannot enter production
    with get_connection() as conn:
        conn.execute(
            """
            UPDATE script_versions
            SET title = ?, sections_json = ?, full_text = ?, is_approved = 0, approved_at = NULL
            WHERE id = ? AND project_id = ?
            """,
            (
                title,
                json.dumps([s.model_dump() for s in validated_sections], indent=2),
                full_text,
                script_id,
                project_id,
            ),
        )
        script_generator._sync_scenes(conn, project_id, validated_sections, now)
        conn.execute(
            """
            UPDATE projects
            SET status = 'script_review', script_approved = 0, updated_at = ?
            WHERE id = ?
            """,
            (now, project_id),
        )
        row = conn.execute(
            "SELECT * FROM script_versions WHERE id = ?", (script_id,)
        ).fetchone()

    updated = script_generator._row_to_script(row, unverified_citations=unverified_all)
    _persist_script_file(project.workspace_path, updated)
    return updated


def regenerate_section(
    project_id: str,
    script_id: str,
    section_id: str,
    model: str | None = None,
    instructions: str = "",
) -> ScriptVersionResponse:
    project = project_manager.get_project(project_id)
    if not project:
        raise ValueError(f"Project not found: {project_id}")

    existing = get_script(project_id, script_id)
    if not existing:
        raise ValueError(f"Script not found: {script_id}")

    target_idx = next((i for i, s in enumerate(existing.sections) if s.id == section_id), None)
    if target_idx is None:
        raise ValueError(f"Section not found: {section_id}")

    sources = source_manager.list_sources(project_id)
    if not sources:
        raise ValueError("Research sources are required to regenerate a script section.")

    selected_model = ai_engine.ensure_model_available(model or existing.model_used or None)
    target = existing.sections[target_idx]

    sources_block = "\n\n".join(
        f"[{src.id}] {src.title} ({src.publisher}): {src.raw_excerpt[:800] or src.summary}"
        for src in sources
    )
    outline_block = "\n".join(
        f"{i + 1}. [{s.kind}] {s.heading}" for i, s in enumerate(existing.sections)
    )

    system_prompt = (
        "You are revising a single section of a YouTube video script. "
        "Return valid JSON only for that section. "
        "Base factual statements strictly on the provided research sources and cite only exact provided source_ids."
    )
    user_prompt = (
        f"Project topic: {project.topic}\n"
        f"Format: {project.format}\n"
        f"Script outline:\n{outline_block}\n\n"
        f"Current section to rewrite (#{target_idx + 1}):\n"
        f"Kind: {target.kind}\n"
        f"Heading: {target.heading}\n"
        f"Narration: {target.narration}\n"
        f"Visual: {target.visual_description}\n"
        f"Duration: {target.estimated_duration_sec}s\n"
        f"Revision instructions: {instructions.strip() or 'Make it clearer, tighter, and more engaging while staying factual.'}\n\n"
        f"RESEARCH SOURCES:\n{sources_block}\n\n"
        "Return JSON:\n"
        "{\n"
        '  "heading": "Updated heading",\n'
        '  "narration": "Updated spoken voiceover",\n'
        '  "visual_description": "Updated visual description",\n'
        '  "estimated_duration_sec": 12,\n'
        '  "source_ids": ["src_1_..."]\n'
        "}\n"
    )

    generated = ai_engine.generate_json(
        model=selected_model,
        system_prompt=system_prompt,
        user_prompt=user_prompt,
    )

    new_narration = str(generated.get("narration", "")).strip()
    if not new_narration:
        raise ai_engine.AIEngineError("Regenerated section returned empty narration.")

    raw_cites = generated.get("source_ids", [])
    cited_list = [str(c).strip() for c in raw_cites] if isinstance(raw_cites, list) else []
    valid_ids, invalid_ids = source_manager.validate_source_ids(project_id, cited_list)

    try:
        est_sec = max(2, int(generated.get("estimated_duration_sec", target.estimated_duration_sec)))
    except (TypeError, ValueError):
        est_sec = target.estimated_duration_sec

    updated_section = ScriptSection(
        id=target.id,
        kind=target.kind,
        heading=str(generated.get("heading", target.heading)).strip() or target.heading,
        narration=new_narration,
        visual_description=str(generated.get("visual_description", target.visual_description)).strip()
        or target.visual_description,
        estimated_duration_sec=est_sec,
        source_ids=valid_ids,
    )

    new_sections = list(existing.sections)
    new_sections[target_idx] = updated_section

    result = update_script(
        project_id,
        script_id,
        ScriptUpdateRequest(title=existing.title, sections=new_sections),
    )
    if invalid_ids:
        result.unverified_citations = invalid_ids
    return result


def approve_script(project_id: str, script_id: str) -> ScriptApprovalResponse:
    project = project_manager.get_project(project_id)
    if not project:
        raise ValueError(f"Project not found: {project_id}")

    existing = get_script(project_id, script_id)
    if not existing:
        raise ValueError(f"Script not found: {script_id}")

    now = _utc_now()
    with get_connection() as conn:
        # Unapprove any prior version for this project, approve selected version
        conn.execute(
            "UPDATE script_versions SET is_approved = 0, approved_at = NULL WHERE project_id = ?",
            (project_id,),
        )
        conn.execute(
            "UPDATE script_versions SET is_approved = 1, approved_at = ? WHERE id = ? AND project_id = ?",
            (now, script_id, project_id),
        )
        script_generator._sync_scenes(conn, project_id, existing.sections, now)
        conn.execute(
            """
            UPDATE projects
            SET status = 'script_approved', script_approved = 1, updated_at = ?
            WHERE id = ?
            """,
            (now, project_id),
        )

    approved = get_script(project_id, script_id)
    if approved:
        _persist_script_file(project.workspace_path, approved)

    return ScriptApprovalResponse(
        project_id=project_id,
        script_id=script_id,
        is_approved=True,
        approved_at=now,
        project_status="script_approved",
    )


def reject_script(project_id: str, script_id: str) -> ScriptApprovalResponse:
    project = project_manager.get_project(project_id)
    if not project:
        raise ValueError(f"Project not found: {project_id}")

    existing = get_script(project_id, script_id)
    if not existing:
        raise ValueError(f"Script not found: {script_id}")

    now = _utc_now()
    with get_connection() as conn:
        conn.execute(
            "UPDATE script_versions SET is_approved = 0, approved_at = NULL WHERE id = ? AND project_id = ?",
            (script_id, project_id),
        )
        conn.execute(
            """
            UPDATE projects
            SET status = 'script_review', script_approved = 0, updated_at = ?
            WHERE id = ?
            """,
            (now, project_id),
        )

    rejected = get_script(project_id, script_id)
    if rejected:
        _persist_script_file(project.workspace_path, rejected)

    return ScriptApprovalResponse(
        project_id=project_id,
        script_id=script_id,
        is_approved=False,
        approved_at=None,
        project_status="script_review",
    )


def check_production_readiness(project_id: str) -> ProductionReadinessResponse:
    project = project_manager.get_project(project_id)
    if not project:
        raise ValueError(f"Project not found: {project_id}")

    with get_connection() as conn:
        row = conn.execute(
            """
            SELECT id FROM script_versions
            WHERE project_id = ? AND is_approved = 1
            ORDER BY version_number DESC LIMIT 1
            """,
            (project_id,),
        ).fetchone()

    if project.script_approved and row:
        return ProductionReadinessResponse(
            project_id=project_id,
            ready_for_production=True,
            script_approved=True,
            approved_script_id=row["id"],
            reason="Script is approved. Ready for narration, visual sourcing, and video rendering.",
        )

    return ProductionReadinessResponse(
        project_id=project_id,
        ready_for_production=False,
        script_approved=False,
        approved_script_id=None,
        reason="Production is locked until a script version is reviewed and explicitly approved.",
    )


def require_approved_script(project_id: str) -> ScriptVersionResponse:
    readiness = check_production_readiness(project_id)
    if not readiness.ready_for_production or not readiness.approved_script_id:
        raise ApprovalRequiredError(readiness.reason)
    script = get_script(project_id, readiness.approved_script_id)
    if not script:
        raise ApprovalRequiredError("Approved script record could not be loaded.")
    return script
