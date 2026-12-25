"""Free web search (DuckDuckGo via ddgs) and SSRF-safe webpage extraction."""

from __future__ import annotations

import asyncio
from typing import Any
from urllib.parse import urlparse

import httpx
from bs4 import BeautifulSoup

from app.config import get_settings
from app.db.models import EvidenceRecord
from app.tools.safety import (
    UnsafeURLError,
    compute_content_hash,
    extract_domain,
    validate_public_url,
)

_MAX_BODY_BYTES = 2 * 1024 * 1024
_USER_AGENT = "OpenInvestigationPlatform/0.1 (+https://github.com/local-research-agent)"

_HIGH_TIER_SUFFIXES = (".gov", ".edu", ".ac.uk", ".int", "nature.com", "science.org", "reuters.com", "apnews.com", "bbc.com", "who.int", "arxiv.org", "wikipedia.org")


def _infer_web_tier(url: str) -> str:
    domain = extract_domain(url)
    if any(domain.endswith(s) or domain == s.lstrip(".") for s in _HIGH_TIER_SUFFIXES):
        return "high"
    return "medium"


def _sync_ddgs_search(query: str, max_results: int) -> list[dict[str, Any]]:
    try:
        from ddgs import DDGS
    except ImportError:
        from duckduckgo_search import DDGS  # type: ignore[no-redef]

    with DDGS() as ddgs:
        return list(ddgs.text(query, max_results=max_results))


def _normalize_search_url(raw_url: str) -> str | None:
    """Accept only absolute http(s) URLs and drop DuckDuckGo relative redirect stubs."""
    url = (raw_url or "").strip()
    if not url:
        return None
    parsed = urlparse(url)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.netloc:
        return None
    if parsed.path.startswith("/go/v1/"):
        return None
    return url


async def web_search(query: str, max_results: int | None = None) -> list[dict[str, Any]]:
    """Run a free DuckDuckGo web search returning normalized hit dicts."""
    limit = max_results or get_settings().max_results_per_source
    try:
        hits = await asyncio.to_thread(_sync_ddgs_search, query, limit)
    except Exception:
        return []

    results: list[dict[str, Any]] = []
    for h in hits:
        url = _normalize_search_url(h.get("href") or h.get("url") or "")
        title = (h.get("title") or url or "Untitled").strip()
        body = (h.get("body") or h.get("snippet") or "").strip()
        if not url or not body:
            continue
        results.append({"title": title, "url": url, "snippet": body})
    return results


def _extract_readable_text(html: str) -> str:
    try:
        import trafilatura

        extracted = trafilatura.extract(
            html,
            include_comments=False,
            include_tables=True,
            no_fallback=False,
        )
        if extracted and len(extracted.strip()) > 120:
            return extracted.strip()
    except Exception:
        pass

    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style", "noscript", "nav", "footer", "header"]):
        tag.decompose()
    text = " ".join(soup.get_text(" ", strip=True).split())
    return text


async def fetch_webpage_text(url: str, max_chars: int = 3500) -> str:
    """Safely fetch and extract readable text from a public URL."""
    safe_url = validate_public_url(url, resolve_dns=True)
    timeout = get_settings().web_timeout_sec
    async with httpx.AsyncClient(
        timeout=timeout,
        follow_redirects=False,
        headers={"User-Agent": _USER_AGENT},
    ) as client:
        current = safe_url
        for _ in range(4):
            resp = await client.get(current)
            if resp.is_redirect and resp.headers.get("location"):
                next_url = str(resp.url.join(resp.headers["location"]))
                current = validate_public_url(next_url, resolve_dns=True)
                continue
            resp.raise_for_status()
            ctype = resp.headers.get("content-type", "").lower()
            if "text/html" not in ctype and "text/plain" not in ctype and "application/xhtml" not in ctype:
                return ""
            raw_bytes = resp.content[:_MAX_BODY_BYTES]
            # Default to UTF-8 when server omits charset so dashes/symbols don't mojibake.
            encoding = resp.charset_encoding or "utf-8"
            html = raw_bytes.decode(encoding, errors="replace")
            if "text/plain" in ctype:
                return html.strip()[:max_chars]
            text = _extract_readable_text(html)
            return text[:max_chars]
    return ""


async def gather_web_evidence(
    query: str,
    sub_question_code: str,
    max_results: int | None = None,
    fetch_top_n: int = 2,
) -> list[EvidenceRecord]:
    """Search the web and optionally enrich top results with extracted page excerpts."""
    hits = await web_search(query, max_results=max_results)
    records: list[EvidenceRecord] = []

    fetch_tasks = []
    for idx, hit in enumerate(hits):
        if idx < fetch_top_n:
            fetch_tasks.append(_safe_fetch_or_empty(hit["url"]))
        else:
            fetch_tasks.append(asyncio.sleep(0, result=""))
    excerpts = await asyncio.gather(*fetch_tasks)

    for hit, excerpt in zip(hits, excerpts):
        full = excerpt or hit["snippet"]
        snippet = (excerpt[:420] if excerpt and len(excerpt) > len(hit["snippet"]) else hit["snippet"])[:500]
        records.append(
            EvidenceRecord(
                sub_question_code=sub_question_code,
                source_type="web",
                source_name="DuckDuckGo Web",
                title=hit["title"],
                url=hit["url"],
                snippet=snippet,
                full_excerpt=full[:3000],
                content_hash=compute_content_hash(f"{hit['url']}|{snippet}"),
                metadata={"query": query, "domain": extract_domain(hit["url"])},
                credibility_tier=_infer_web_tier(hit["url"]),  # type: ignore[arg-type]
                relevance_score=0.65,
            )
        )
    return records


async def _safe_fetch_or_empty(url: str) -> str:
    try:
        return await fetch_webpage_text(url)
    except (UnsafeURLError, httpx.HTTPError, Exception):
        return ""
