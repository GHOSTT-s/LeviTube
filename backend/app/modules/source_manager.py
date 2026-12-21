"""Source persistence, deduplication, attribution, and reliability tracking."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import sqlite3
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse
import uuid

from app.database import get_connection
from app.models import ReliabilityStatus, ResearchSourceResponse


REPUTABLE_DOMAINS = (
    "wikipedia.org",
    "wikimedia.org",
    "nasa.gov",
    "noaa.gov",
    "nih.gov",
    "cdc.gov",
    "edu",
    "gov",
    "nature.com",
    "sciencedirect.com",
    "britannica.com",
    "smithsonianmag.com",
    "bbc.com",
    "bbc.co.uk",
    "reuters.com",
    "apnews.com",
    "arxiv.org",
)


@dataclass
class RawSourceCandidate:
    url: str
    title: str
    publisher: str
    published_at: str
    summary: str
    raw_excerpt: str
    attribution: str
    license_info: str
    http_ok: bool = True


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def normalize_url(url: str) -> str:
    parsed = urlparse(url.strip())
    scheme = (parsed.scheme or "https").lower()
    netloc = parsed.netloc.lower()
    if netloc.startswith("www."):
        netloc = netloc[4:]
    path = parsed.path.rstrip("/") or "/"
    filtered_query = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if not k.lower().startswith(("utm_", "fbclid", "gclid", "ref"))
    ]
    return urlunparse((scheme, netloc, path, "", urlencode(filtered_query), ""))


def assess_reliability(url: str, excerpt_length: int, http_ok: bool) -> ReliabilityStatus:
    if not http_ok:
        return "unavailable"
    host = urlparse(url).netloc.lower()
    if excerpt_length < 80:
        return "low_reliability"
    for domain in REPUTABLE_DOMAINS:
        if host == domain or host.endswith(f".{domain}"):
            return "verified"
    return "unverified"


def _row_to_source(row: sqlite3.Row) -> ResearchSourceResponse:
    return ResearchSourceResponse(
        id=row["id"],
        project_id=row["project_id"],
        url=row["url"],
        title=row["title"],
        publisher=row["publisher"] or "",
        published_at=row["published_at"] or "",
        summary=row["summary"] or "",
        raw_excerpt=row["raw_excerpt"] or "",
        attribution=row["attribution"] or "",
        license_info=row["license_info"] or "",
        reliability_status=row["reliability_status"],
        created_at=row["created_at"],
    )


def deduplicate_candidates(candidates: list[RawSourceCandidate]) -> list[RawSourceCandidate]:
    seen_urls: set[str] = set()
    seen_titles: set[str] = set()
    unique: list[RawSourceCandidate] = []
    for item in candidates:
        norm_url = normalize_url(item.url)
        norm_title = " ".join(item.title.lower().split())
        if not norm_url or norm_url in seen_urls:
            continue
        if norm_title and norm_title in seen_titles:
            continue
        seen_urls.add(norm_url)
        if norm_title:
            seen_titles.add(norm_title)
        unique.append(item)
    return unique


def replace_project_sources(
    project_id: str, candidates: list[RawSourceCandidate]
) -> list[ResearchSourceResponse]:
    unique = deduplicate_candidates(candidates)
    now = _utc_now()
    saved: list[ResearchSourceResponse] = []

    with get_connection() as conn:
        conn.execute("DELETE FROM research_sources WHERE project_id = ?", (project_id,))
        for idx, item in enumerate(unique, start=1):
            source_id = f"src_{idx}_{uuid.uuid4().hex[:6]}"
            reliability = assess_reliability(
                item.url, len(item.raw_excerpt or item.summary), item.http_ok
            )
            conn.execute(
                """
                INSERT INTO research_sources (
                    id, project_id, url, title, publisher, published_at,
                    summary, raw_excerpt, attribution, license_info,
                    reliability_status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    source_id,
                    project_id,
                    item.url.strip(),
                    item.title.strip(),
                    item.publisher.strip(),
                    item.published_at.strip(),
                    item.summary.strip(),
                    item.raw_excerpt.strip(),
                    item.attribution.strip(),
                    item.license_info.strip(),
                    reliability,
                    now,
                ),
            )
            row = conn.execute(
                "SELECT * FROM research_sources WHERE id = ?", (source_id,)
            ).fetchone()
            saved.append(_row_to_source(row))
    return saved


def list_sources(project_id: str) -> list[ResearchSourceResponse]:
    with get_connection() as conn:
        rows = conn.execute(
            "SELECT * FROM research_sources WHERE project_id = ? ORDER BY created_at ASC, id ASC",
            (project_id,),
        ).fetchall()
    return [_row_to_source(row) for row in rows]


def delete_source(project_id: str, source_id: str) -> bool:
    with get_connection() as conn:
        cursor = conn.execute(
            "DELETE FROM research_sources WHERE project_id = ? AND id = ?",
            (project_id, source_id),
        )
        return cursor.rowcount > 0


def validate_source_ids(project_id: str, cited_ids: list[str]) -> tuple[list[str], list[str]]:
    known = {src.id for src in list_sources(project_id)}
    valid: list[str] = []
    invalid: list[str] = []
    for cid in cited_ids:
        if cid in known:
            if cid not in valid:
                valid.append(cid)
        elif cid not in invalid:
            invalid.append(cid)
    return valid, invalid
