"""Online research engine using free public sources (Wikipedia + DuckDuckGo)."""

from __future__ import annotations

from datetime import datetime, timezone
import json
import logging
from pathlib import Path
import re
from urllib.parse import parse_qs, unquote, urlparse

from bs4 import BeautifulSoup
import httpx

from app.database import get_connection
from app.models import (
    KeyFact,
    ResearchBriefResponse,
    ResearchProvider,
    ResearchSourceResponse,
)
from app.modules import project_manager, source_manager
from app.modules.source_manager import RawSourceCandidate

logger = logging.getLogger(__name__)

USER_AGENT = "LeviTube/0.1 (local-research-assistant; +https://github.com/GHOSTT-s/LeviTube)"
MAX_PAGE_BYTES = 450_000


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _clean_text(text: str, max_chars: int = 1800) -> str:
    collapsed = re.sub(r"\s+", " ", text).strip()
    if len(collapsed) <= max_chars:
        return collapsed
    return collapsed[: max_chars - 3].rstrip() + "..."


def _split_sentences(text: str) -> list[str]:
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [p.strip() for p in parts if len(p.strip()) >= 35]


def search_wikipedia(
    topic: str, limit: int, language: str = "en", client: httpx.Client | None = None
) -> tuple[list[RawSourceCandidate], list[str]]:
    lang = (language or "en").split("-")[0].lower()
    if not lang.isalpha():
        lang = "en"
    warnings: list[str] = []
    results: list[RawSourceCandidate] = []
    close_client = client is None
    http = client or httpx.Client(
        timeout=10.0,
        follow_redirects=True,
        headers={"User-Agent": USER_AGENT},
    )

    try:
        search_resp = http.get(
            f"https://{lang}.wikipedia.org/w/api.php",
            params={
                "action": "query",
                "list": "search",
                "srsearch": topic,
                "srlimit": limit,
                "format": "json",
            },
        )
        if search_resp.status_code == 429:
            warnings.append("Wikipedia rate-limited the request (HTTP 429).")
            return results, warnings
        search_resp.raise_for_status()
        hits = search_resp.json().get("query", {}).get("search", [])

        for hit in hits[:limit]:
            title = hit.get("title", "").strip()
            if not title:
                continue
            slug = title.replace(" ", "_")
            summary_resp = http.get(
                f"https://{lang}.wikipedia.org/api/rest_v1/page/summary/{slug}"
            )
            if summary_resp.status_code != 200:
                continue
            data = summary_resp.json()
            extract = _clean_text(data.get("extract", ""), max_chars=1800)
            if not extract:
                continue
            page_url = (
                data.get("content_urls", {}).get("desktop", {}).get("page")
                or f"https://{lang}.wikipedia.org/wiki/{slug}"
            )
            timestamp = data.get("timestamp", "")
            summary = _clean_text(data.get("description") or extract, max_chars=420)
            results.append(
                RawSourceCandidate(
                    url=page_url,
                    title=data.get("title") or title,
                    publisher="Wikipedia",
                    published_at=timestamp,
                    summary=summary,
                    raw_excerpt=extract,
                    attribution=f'"{title}" — Wikipedia contributors ({page_url})',
                    license_info="CC BY-SA 4.0",
                    http_ok=True,
                )
            )
    except httpx.HTTPError as exc:
        warnings.append(f"Wikipedia search unavailable: {exc}")
    finally:
        if close_client:
            http.close()
    return results, warnings


def _unwrap_ddg_url(href: str) -> str:
    if not href:
        return ""
    if href.startswith("//"):
        href = "https:" + href
    parsed = urlparse(href)
    if "duckduckgo.com" in parsed.netloc and parsed.path.startswith("/l/"):
        qs = parse_qs(parsed.query)
        target = qs.get("uddg", [""])[0]
        return unquote(target) if target else ""
    return href


def _extract_webpage_candidate(
    url: str, fallback_title: str, fallback_snippet: str, http: httpx.Client
) -> RawSourceCandidate:
    host = urlparse(url).netloc.replace("www.", "")
    try:
        resp = http.get(url, timeout=8.0)
        if resp.status_code >= 400 or "text/html" not in resp.headers.get("content-type", ""):
            return RawSourceCandidate(
                url=url,
                title=fallback_title or host,
                publisher=host,
                published_at="",
                summary=_clean_text(fallback_snippet, 350),
                raw_excerpt=_clean_text(fallback_snippet, 1200),
                attribution=f"{fallback_title or host} ({url})",
                license_info="Refer to publisher terms",
                http_ok=resp.status_code < 400,
            )
        html = resp.text[:MAX_PAGE_BYTES]
        soup = BeautifulSoup(html, "html.parser")
        for tag in soup(["script", "style", "nav", "footer", "header", "noscript", "aside"]):
            tag.decompose()

        title = (
            (soup.title.string.strip() if soup.title and soup.title.string else "")
            or fallback_title
            or host
        )
        meta_site = soup.find("meta", attrs={"property": "og:site_name"})
        publisher = (meta_site.get("content", "").strip() if meta_site else "") or host

        meta_pub = soup.find("meta", attrs={"property": "article:published_time"}) or soup.find(
            "meta", attrs={"name": "date"}
        )
        published_at = meta_pub.get("content", "").strip() if meta_pub else ""

        meta_desc = soup.find("meta", attrs={"name": "description"}) or soup.find(
            "meta", attrs={"property": "og:description"}
        )
        description = (meta_desc.get("content", "").strip() if meta_desc else "") or fallback_snippet

        paragraphs = [p.get_text(" ", strip=True) for p in soup.find_all("p")]
        meaningful = [p for p in paragraphs if len(p) >= 40]
        body_text = _clean_text(" ".join(meaningful[:12]) or fallback_snippet, max_chars=1800)

        return RawSourceCandidate(
            url=url,
            title=_clean_text(title, 180),
            publisher=publisher,
            published_at=published_at,
            summary=_clean_text(description or body_text, 420),
            raw_excerpt=body_text,
            attribution=f"{publisher} — {title} ({url})",
            license_info="Refer to publisher terms",
            http_ok=True,
        )
    except httpx.HTTPError:
        return RawSourceCandidate(
            url=url,
            title=fallback_title or host,
            publisher=host,
            published_at="",
            summary=_clean_text(fallback_snippet, 350),
            raw_excerpt=_clean_text(fallback_snippet, 1200),
            attribution=f"{fallback_title or host} ({url})",
            license_info="Refer to publisher terms",
            http_ok=False,
        )


def search_duckduckgo(
    topic: str, limit: int, client: httpx.Client | None = None
) -> tuple[list[RawSourceCandidate], list[str]]:
    warnings: list[str] = []
    results: list[RawSourceCandidate] = []
    close_client = client is None
    http = client or httpx.Client(
        timeout=10.0,
        follow_redirects=True,
        headers={"User-Agent": USER_AGENT},
    )

    try:
        resp = http.post(
            "https://html.duckduckgo.com/html/",
            data={"q": topic},
        )
        if resp.status_code == 429:
            warnings.append("DuckDuckGo rate-limited the request (HTTP 429).")
            return results, warnings
        resp.raise_for_status()
        soup = BeautifulSoup(resp.text, "html.parser")
        cards = soup.select(".result")
        for card in cards:
            if len(results) >= limit:
                break
            link = card.select_one("a.result__a")
            if not link:
                continue
            target_url = _unwrap_ddg_url(link.get("href", ""))
            if not target_url.startswith(("http://", "https://")):
                continue
            title = link.get_text(" ", strip=True)
            snippet_el = card.select_one(".result__snippet")
            snippet = snippet_el.get_text(" ", strip=True) if snippet_el else ""
            candidate = _extract_webpage_candidate(target_url, title, snippet, http)
            results.append(candidate)
    except httpx.HTTPError as exc:
        warnings.append(f"DuckDuckGo search unavailable: {exc}")
    finally:
        if close_client:
            http.close()
    return results, warnings


def _build_research_brief(
    project_id: str,
    topic: str,
    providers_used: list[str],
    sources: list[ResearchSourceResponse],
    warnings: list[str],
) -> ResearchBriefResponse:
    key_facts: list[KeyFact] = []
    summary_parts: list[str] = []

    for src in sources:
        if src.summary:
            summary_parts.append(src.summary)
        sentences = _split_sentences(src.raw_excerpt or src.summary)
        for sent in sentences[:2]:
            key_facts.append(
                KeyFact(
                    fact=_clean_text(sent, 260),
                    source_id=src.id,
                    source_title=src.title,
                )
            )
            if len(key_facts) >= 12:
                break
        if len(key_facts) >= 12:
            break

    combined_summary = _clean_text(
        " ".join(summary_parts[:3])
        if summary_parts
        else "No textual summaries were extracted from the retrieved sources.",
        max_chars=900,
    )

    return ResearchBriefResponse(
        project_id=project_id,
        topic=topic,
        providers_used=providers_used,
        summary=combined_summary,
        key_facts=key_facts,
        sources=sources,
        warnings=warnings,
        generated_at=_utc_now(),
    )


def _update_project_status(project_id: str, status: str) -> None:
    with get_connection() as conn:
        conn.execute(
            "UPDATE projects SET status = ?, updated_at = ? WHERE id = ?",
            (status, _utc_now(), project_id),
        )


def run_research(
    project_id: str,
    providers: list[ResearchProvider],
    max_sources: int = 6,
) -> ResearchBriefResponse:
    project = project_manager.get_project(project_id)
    if not project:
        raise ValueError(f"Project not found: {project_id}")

    _update_project_status(project_id, "researching")
    candidates: list[RawSourceCandidate] = []
    warnings: list[str] = []
    per_provider = max(2, (max_sources + len(providers) - 1) // max(1, len(providers)))

    for provider in providers:
        if provider == "wikipedia":
            found, warn = search_wikipedia(project.topic, limit=per_provider, language=project.language)
            candidates.extend(found)
            warnings.extend(warn)
        elif provider == "duckduckgo":
            found, warn = search_duckduckgo(project.topic, limit=per_provider)
            candidates.extend(found)
            warnings.extend(warn)

    saved_sources = source_manager.replace_project_sources(project_id, candidates[: max_sources * 2])
    saved_sources = saved_sources[:max_sources]

    if not saved_sources:
        _update_project_status(project_id, "failed")
        warnings.append(
            "No research sources could be retrieved. Check internet connectivity or refine the project topic."
        )
    else:
        _update_project_status(project_id, "researched")

    brief = _build_research_brief(
        project_id=project_id,
        topic=project.topic,
        providers_used=list(providers),
        sources=saved_sources,
        warnings=warnings,
    )

    brief_path = Path(project.workspace_path) / "research" / "research_brief.json"
    brief_path.parent.mkdir(parents=True, exist_ok=True)
    brief_path.write_text(brief.model_dump_json(indent=2), encoding="utf-8")
    return brief


def get_research_brief(project_id: str) -> ResearchBriefResponse | None:
    project = project_manager.get_project(project_id)
    if not project:
        return None
    brief_path = Path(project.workspace_path) / "research" / "research_brief.json"
    sources = source_manager.list_sources(project_id)
    if brief_path.is_file():
        try:
            data = json.loads(brief_path.read_text(encoding="utf-8"))
            data["sources"] = [s.model_dump() for s in sources]
            return ResearchBriefResponse.model_validate(data)
        except Exception as exc:
            logger.warning("Failed to load cached research brief: %s", exc)
    if not sources:
        return None
    return _build_research_brief(
        project_id=project_id,
        topic=project.topic,
        providers_used=[],
        sources=sources,
        warnings=[],
    )
