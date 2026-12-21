"""Open-license visual asset retrieval (Wikimedia Commons, Openverse) and Pillow graphic fallback."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import logging
from pathlib import Path
import re
import textwrap
import uuid

from bs4 import BeautifulSoup
import httpx
from PIL import Image, ImageDraw, ImageFont

from app.database import get_connection
from app.models import (
    MediaAssetResponse,
    SceneVisualReplaceRequest,
    VisualCollectionResponse,
    VisualProvider,
    VisualSourceRequest,
)
from app.modules import project_manager, script_review

logger = logging.getLogger(__name__)

USER_AGENT = "LeviTube/0.1 (local-media-sourcer; +https://github.com/GHOSTT-s/LeviTube)"
MAX_IMAGE_BYTES = 12 * 1024 * 1024
ALLOWED_LICENSE_KEYWORDS = (
    "cc0",
    "public domain",
    "pd-",
    "cc by",
    "cc-by",
    "pdm",
    "by-sa",
    "by",
)
DISALLOWED_LICENSE_KEYWORDS = ("noncommercial", "nc", "nd", "noderivs", "all rights reserved", "copyrighted")


@dataclass
class MediaCandidate:
    provider: str
    source_url: str
    download_url: str
    author: str
    license_name: str
    license_url: str
    attribution_text: str


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _strip_html(raw: str) -> str:
    if not raw:
        return ""
    return " ".join(BeautifulSoup(raw, "html.parser").get_text(" ", strip=True).split())


def is_permitted_license(license_name: str) -> bool:
    norm = (license_name or "").strip().lower()
    if not norm:
        return False
    if any(bad in norm for bad in DISALLOWED_LICENSE_KEYWORDS):
        return False
    return any(ok in norm for ok in ALLOWED_LICENSE_KEYWORDS)


def _extract_search_query(topic: str, visual_description: str, heading: str) -> str:
    text = f"{visual_description} {heading} {topic}"
    words = re.findall(r"[A-Za-z0-9]{3,}", text)
    stop = {
        "the", "and", "for", "with", "that", "this", "from", "into", "showing",
        "visual", "graphic", "illustrating", "scene", "clip", "footage", "image",
        "about", "how", "why", "what", "are", "was", "were", "have", "has",
    }
    filtered: list[str] = []
    for w in words:
        lw = w.lower()
        if lw not in stop and lw not in filtered:
            filtered.append(lw)
        if len(filtered) >= 5:
            break
    return " ".join(filtered) or topic


def search_wikimedia_commons(
    query: str, limit: int = 5, client: httpx.Client | None = None
) -> tuple[list[MediaCandidate], list[str]]:
    warnings: list[str] = []
    candidates: list[MediaCandidate] = []
    close_client = client is None
    http = client or httpx.Client(timeout=10.0, follow_redirects=True, headers={"User-Agent": USER_AGENT})

    try:
        resp = http.get(
            "https://commons.wikimedia.org/w/api.php",
            params={
                "action": "query",
                "generator": "search",
                "gsrnamespace": "6",  # File: namespace
                "gsrsearch": query,
                "gsrlimit": limit * 2,
                "prop": "imageinfo",
                "iiprop": "url|extmetadata|mime|size",
                "iiurlwidth": 1600,
                "format": "json",
            },
        )
        if resp.status_code == 429:
            warnings.append("Wikimedia Commons rate-limited the request (HTTP 429).")
            return candidates, warnings
        resp.raise_for_status()
        pages = resp.json().get("query", {}).get("pages", {})
        for page in pages.values():
            infos = page.get("imageinfo", [])
            if not infos:
                continue
            info = infos[0]
            mime = info.get("mime", "")
            if mime not in ("image/jpeg", "image/png", "image/webp"):
                continue
            width = int(info.get("width", 0) or 0)
            height = int(info.get("height", 0) or 0)
            if width < 480 or height < 320:
                continue

            meta = info.get("extmetadata", {})
            license_name = _strip_html(meta.get("LicenseShortName", {}).get("value", ""))
            if not is_permitted_license(license_name):
                continue
            license_url = _strip_html(meta.get("LicenseUrl", {}).get("value", ""))
            author = _strip_html(meta.get("Artist", {}).get("value", "")) or "Wikimedia Commons contributor"
            desc_url = info.get("descriptionurl", "") or info.get("url", "")
            dl_url = info.get("thumburl") or info.get("url", "")
            if not dl_url:
                continue

            title = page.get("title", "Image").replace("File:", "")
            attribution = f"{title} by {author} ({license_name}) via Wikimedia Commons — {desc_url}"
            candidates.append(
                MediaCandidate(
                    provider="wikimedia",
                    source_url=desc_url,
                    download_url=dl_url,
                    author=author[:180],
                    license_name=license_name[:80],
                    license_url=license_url[:240],
                    attribution_text=attribution[:400],
                )
            )
            if len(candidates) >= limit:
                break
    except httpx.HTTPError as exc:
        warnings.append(f"Wikimedia Commons search failed: {exc}")
    finally:
        if close_client:
            http.close()
    return candidates, warnings


def search_openverse(
    query: str, limit: int = 5, client: httpx.Client | None = None
) -> tuple[list[MediaCandidate], list[str]]:
    warnings: list[str] = []
    candidates: list[MediaCandidate] = []
    close_client = client is None
    http = client or httpx.Client(timeout=10.0, follow_redirects=True, headers={"User-Agent": USER_AGENT})

    try:
        resp = http.get(
            "https://api.openverse.org/v1/images/",
            params={
                "q": query,
                "page_size": limit * 2,
                "license_type": "commercial,modification",
            },
        )
        if resp.status_code == 429:
            warnings.append("Openverse rate-limited the request (HTTP 429).")
            return candidates, warnings
        resp.raise_for_status()
        items = resp.json().get("results", [])
        for item in items:
            dl_url = item.get("url", "")
            if not dl_url:
                continue
            width = int(item.get("width", 0) or 0)
            height = int(item.get("height", 0) or 0)
            if width and height and (width < 480 or height < 320):
                continue
            lic = f"CC {item.get('license', '').upper()}".strip()
            if not is_permitted_license(lic):
                continue
            author = (item.get("creator") or "Openverse contributor").strip()
            src_url = item.get("foreign_landing_url") or dl_url
            lic_url = item.get("license_url") or ""
            attr = item.get("attribution") or f"{item.get('title') or 'Image'} by {author} ({lic}) — {src_url}"
            candidates.append(
                MediaCandidate(
                    provider="openverse",
                    source_url=src_url,
                    download_url=dl_url,
                    author=author[:180],
                    license_name=lic[:80],
                    license_url=lic_url[:240],
                    attribution_text=attr[:400],
                )
            )
            if len(candidates) >= limit:
                break
    except httpx.HTTPError as exc:
        warnings.append(f"Openverse search failed: {exc}")
    finally:
        if close_client:
            http.close()
    return candidates, warnings


def _download_and_validate_image(url: str, dest_path: Path, http: httpx.Client) -> bool:
    try:
        resp = http.get(url, timeout=15.0)
        if resp.status_code != 200:
            return False
        content = resp.content
        if not content or len(content) > MAX_IMAGE_BYTES:
            return False
        dest_path.parent.mkdir(parents=True, exist_ok=True)
        temp_path = dest_path.with_suffix(".tmp")
        temp_path.write_bytes(content)
        with Image.open(temp_path) as img:
            img.verify()
        with Image.open(temp_path) as img:
            w, h = img.size
            if w < 320 or h < 240:
                temp_path.unlink(missing_ok=True)
                return False
            rgb = img.convert("RGB")
            rgb.save(dest_path, format="JPEG", quality=90)
        temp_path.unlink(missing_ok=True)
        return True
    except Exception:
        return False


def _load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "C:/Windows/Fonts/segoeui.ttf",
        "C:/Windows/Fonts/arial.ttf",
    ]
    for path in candidates:
        if Path(path).is_file():
            try:
                return ImageFont.truetype(path, size=size)
            except OSError:
                continue
    return ImageFont.load_default()


def generate_scene_graphic(
    out_path: Path,
    *,
    is_shorts: bool,
    scene_index: int,
    heading: str,
    body_text: str,
    topic: str,
) -> Path:
    width, height = (1080, 1920) if is_shorts else (1920, 1080)
    palettes = [
        ((15, 23, 42), (59, 130, 246)),
        ((17, 24, 39), (16, 185, 129)),
        ((24, 24, 27), (168, 85, 247)),
        ((15, 23, 42), (245, 158, 11)),
    ]
    bg, accent = palettes[(scene_index - 1) % len(palettes)]

    img = Image.new("RGB", (width, height), color=bg)
    draw = ImageDraw.Draw(img)

    # Clean geometric framing
    margin = int(width * 0.08)
    draw.rectangle([margin, margin, width - margin, margin + 10], fill=accent)
    draw.rectangle(
        [margin, height - margin - 6, width - margin, height - margin],
        fill=(37, 47, 66),
    )

    kicker_font = _load_font(34 if is_shorts else 32)
    title_font = _load_font(68 if is_shorts else 72)
    body_font = _load_font(42 if is_shorts else 40)

    y = margin + 60
    draw.text((margin, y), f"SCENE {scene_index:02d}  •  {topic[:42].upper()}", fill=accent, font=kicker_font)
    y += 90

    wrapped_title = textwrap.wrap(heading, width=22 if is_shorts else 34)[:3]
    for line in wrapped_title:
        draw.text((margin, y), line, fill=(238, 242, 255), font=title_font)
        y += 88

    y += 36
    wrapped_body = textwrap.wrap(body_text, width=34 if is_shorts else 58)[:8]
    for line in wrapped_body:
        draw.text((margin, y), line, fill=(186, 198, 219), font=body_font)
        y += 58

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_path, format="PNG")
    return out_path


def _write_attribution_file(workspace_path: str, assets: list[MediaAssetResponse]) -> str:
    attr_path = Path(workspace_path) / "media" / "attribution.txt"
    attr_path.parent.mkdir(parents=True, exist_ok=True)
    lines = ["LeviTube Media Attribution & Licenses", "=" * 40, ""]
    for asset in assets:
        lines.append(
            f"Scene {asset.scene_index or '-'}: {asset.attribution_text} "
            f"[{asset.license_name}] ({asset.source_url})"
        )
    attr_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(attr_path)


def _fetch_scenes(project_id: str) -> list[dict]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM scenes WHERE project_id = ? ORDER BY scene_index ASC",
            (project_id,),
        ).fetchall()
    return [dict(r) for r in rows]


def _save_scene_media(
    project_id: str,
    scene: dict,
    *,
    provider: str,
    source_url: str,
    local_path: Path,
    media_type: str,
    author: str,
    license_name: str,
    license_url: str,
    attribution_text: str,
) -> MediaAssetResponse:
    media_id = f"med_{scene['scene_index']:02d}_{uuid.uuid4().hex[:6]}"
    now = _utc_now()
    with get_connection() as conn:
        conn.execute(
            "DELETE FROM media_references WHERE project_id = ? AND scene_id = ?",
            (project_id, scene["id"]),
        )
        conn.execute(
            """
            INSERT INTO media_references (
                id, project_id, scene_id, source_provider, source_url, local_path,
                media_type, author, license_name, license_url, attribution_text, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                media_id,
                project_id,
                scene["id"],
                provider,
                source_url,
                str(local_path),
                media_type,
                author,
                license_name,
                license_url,
                attribution_text,
                now,
            ),
        )
    return MediaAssetResponse(
        id=media_id,
        project_id=project_id,
        scene_id=scene["id"],
        scene_index=scene["scene_index"],
        scene_heading=scene["section_name"],
        source_provider=provider,
        source_url=source_url,
        local_path=str(local_path),
        preview_url=f"/api/projects/{project_id}/visuals/{media_id}/file",
        media_type=media_type,  # type: ignore[arg-type]
        author=author,
        license_name=license_name,
        license_url=license_url,
        attribution_text=attribution_text,
        created_at=now,
    )


def _source_single_scene(
    project_id: str,
    topic: str,
    is_shorts: bool,
    workspace_path: str,
    scene: dict,
    providers: list[VisualProvider],
    fallback_to_graphic: bool,
    custom_query: str = "",
    force_graphic: bool = False,
    used_urls: set[str] | None = None,
) -> tuple[MediaAssetResponse, list[str]]:
    media_dir = Path(workspace_path) / "media"
    media_dir.mkdir(parents=True, exist_ok=True)
    warnings: list[str] = []
    used = used_urls if used_urls is not None else set()

    if not force_graphic:
        query = custom_query.strip() or _extract_search_query(
            topic, scene["visual_description"], scene["section_name"]
        )
        candidates: list[MediaCandidate] = []
        with httpx.Client(timeout=12.0, follow_redirects=True, headers={"User-Agent": USER_AGENT}) as http:
            for provider in providers:
                if provider == "wikimedia":
                    found, warn = search_wikimedia_commons(query, limit=4, client=http)
                    candidates.extend(found)
                    warnings.extend(warn)
                elif provider == "openverse":
                    found, warn = search_openverse(query, limit=4, client=http)
                    candidates.extend(found)
                    warnings.extend(warn)

            for cand in candidates:
                if cand.source_url in used:
                    continue
                dest = media_dir / f"scene_{scene['scene_index']:02d}.jpg"
                if _download_and_validate_image(cand.download_url, dest, http):
                    used.add(cand.source_url)
                    asset = _save_scene_media(
                        project_id,
                        scene,
                        provider=cand.provider,
                        source_url=cand.source_url,
                        local_path=dest,
                        media_type="image",
                        author=cand.author,
                        license_name=cand.license_name,
                        license_url=cand.license_url,
                        attribution_text=cand.attribution_text,
                    )
                    return asset, warnings

    if not fallback_to_graphic and not force_graphic:
        raise RuntimeError(f"No permitted visual asset found for scene {scene['scene_index']}.")

    graphic_path = media_dir / f"scene_{scene['scene_index']:02d}_graphic.png"
    generate_scene_graphic(
        graphic_path,
        is_shorts=is_shorts,
        scene_index=scene["scene_index"],
        heading=scene["section_name"],
        body_text=scene["visual_description"] or scene["narration_text"],
        topic=topic,
    )
    asset = _save_scene_media(
        project_id,
        scene,
        provider="levitube_graphic",
        source_url="local://generated-graphic",
        local_path=graphic_path,
        media_type="graphic",
        author="LeviTube Local Generator",
        license_name="Original Generated Graphic",
        license_url="",
        attribution_text=f"Scene {scene['scene_index']} graphic generated locally by LeviTube",
    )
    return asset, warnings


def source_project_visuals(
    project_id: str, req: VisualSourceRequest
) -> VisualCollectionResponse:
    project = project_manager.get_project(project_id)
    if not project:
        raise ValueError(f"Project not found: {project_id}")

    script_review.require_approved_script(project_id)
    scenes = _fetch_scenes(project_id)
    if not scenes:
        raise ValueError("No scenes exist for this project.")

    assets: list[MediaAssetResponse] = []
    warnings: list[str] = []
    used_urls: set[str] = set()
    is_shorts = project.format == "shorts"

    for scene in scenes:
        asset, scene_warnings = _source_single_scene(
            project_id=project_id,
            topic=project.topic,
            is_shorts=is_shorts,
            workspace_path=project.workspace_path,
            scene=scene,
            providers=req.providers,
            fallback_to_graphic=req.fallback_to_graphic,
            used_urls=used_urls,
        )
        assets.append(asset)
        for w in scene_warnings:
            if w not in warnings:
                warnings.append(w)

    attr_file = _write_attribution_file(project.workspace_path, assets)
    return VisualCollectionResponse(
        project_id=project_id,
        assets=assets,
        warnings=warnings,
        attribution_file=attr_file,
    )


def replace_scene_visual(
    project_id: str, scene_id: str, req: SceneVisualReplaceRequest
) -> MediaAssetResponse:
    project = project_manager.get_project(project_id)
    if not project:
        raise ValueError(f"Project not found: {project_id}")
    script_review.require_approved_script(project_id)

    scenes = _fetch_scenes(project_id)
    scene = next((s for s in scenes if s["id"] == scene_id), None)
    if not scene:
        raise ValueError(f"Scene not found: {scene_id}")

    asset, _ = _source_single_scene(
        project_id=project_id,
        topic=project.topic,
        is_shorts=project.format == "shorts",
        workspace_path=project.workspace_path,
        scene=scene,
        providers=req.providers,
        fallback_to_graphic=True,
        custom_query=req.query,
        force_graphic=req.force_graphic,
    )
    all_assets = list_project_visuals(project_id).assets
    _write_attribution_file(project.workspace_path, all_assets)
    return asset


def list_project_visuals(project_id: str) -> VisualCollectionResponse:
    project = project_manager.get_project(project_id)
    if not project:
        raise ValueError(f"Project not found: {project_id}")

    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT m.*, s.scene_index, s.section_name
            FROM media_references m
            LEFT JOIN scenes s ON m.scene_id = s.id
            WHERE m.project_id = ?
            ORDER BY COALESCE(s.scene_index, 999) ASC, m.created_at ASC
            """,
            (project_id,),
        ).fetchall()

    assets = [
        MediaAssetResponse(
            id=row["id"],
            project_id=row["project_id"],
            scene_id=row["scene_id"],
            scene_index=row["scene_index"],
            scene_heading=row["section_name"] or "",
            source_provider=row["source_provider"],
            source_url=row["source_url"],
            local_path=row["local_path"],
            preview_url=f"/api/projects/{project_id}/visuals/{row['id']}/file",
            media_type=row["media_type"],
            author=row["author"] or "",
            license_name=row["license_name"] or "",
            license_url=row["license_url"] or "",
            attribution_text=row["attribution_text"] or "",
            created_at=row["created_at"],
        )
        for row in rows
        if row["local_path"] and Path(row["local_path"]).is_file()
    ]
    attr_path = Path(project.workspace_path) / "media" / "attribution.txt"
    return VisualCollectionResponse(
        project_id=project_id,
        assets=assets,
        warnings=[],
        attribution_file=str(attr_path) if attr_path.is_file() else "",
    )


def get_media_file_path(project_id: str, media_id: str) -> Path | None:
    with get_connection() as conn:
        row = conn.execute(
            "SELECT local_path FROM media_references WHERE project_id = ? AND id = ?",
            (project_id, media_id),
        ).fetchone()
    if not row or not row["local_path"]:
        return None
    p = Path(row["local_path"])
    return p if p.is_file() else None
