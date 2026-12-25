"""Free, no-key academic & knowledge source adapters: Wikipedia, arXiv, CrossRef, PubMed."""

from __future__ import annotations

import asyncio
import xml.etree.ElementTree as ET
from typing import Any

import httpx

from app.config import get_settings
from app.db.models import EvidenceRecord
from app.tools.safety import compute_content_hash

_HEADERS = {"User-Agent": "OpenInvestigationPlatform/0.1 (mailto:research@localhost)"}


def _clean_text(raw: str | None, limit: int = 2500) -> str:
    if not raw:
        return ""
    return " ".join(raw.split())[:limit]


async def search_wikipedia(
    query: str, sub_question_code: str = "SQ-1", max_results: int = 3
) -> list[EvidenceRecord]:
    timeout = get_settings().web_timeout_sec
    url = "https://en.wikipedia.org/w/api.php"
    params = {
        "action": "query",
        "generator": "search",
        "gsrsearch": query,
        "gsrlimit": max_results,
        "prop": "extracts|info",
        "exintro": 1,
        "explaintext": 1,
        "exsentences": 6,
        "inprop": "url",
        "format": "json",
    }
    try:
        async with httpx.AsyncClient(timeout=timeout, headers=_HEADERS) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            data = resp.json()
    except Exception:
        return []

    pages = data.get("query", {}).get("pages", {})
    records: list[EvidenceRecord] = []
    for page in pages.values():
        extract = _clean_text(page.get("extract"))
        title = page.get("title", "Wikipedia Article")
        page_url = page.get("fullurl") or f"https://en.wikipedia.org/wiki/{title.replace(' ', '_')}"
        if not extract:
            continue
        records.append(
            EvidenceRecord(
                sub_question_code=sub_question_code,
                source_type="academic",
                source_name="Wikipedia",
                title=title,
                url=page_url,
                snippet=extract[:450],
                full_excerpt=extract,
                content_hash=compute_content_hash(f"wiki|{title}|{extract[:200]}"),
                metadata={"query": query, "source_api": "wikipedia"},
                credibility_tier="medium",
                relevance_score=0.72,
            )
        )
    return records


def parse_arxiv_atom(xml_text: str, query: str, sub_question_code: str) -> list[EvidenceRecord]:
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError:
        return []

    records: list[EvidenceRecord] = []
    for entry in root.findall("atom:entry", ns):
        title = _clean_text(entry.findtext("atom:title", "", ns), 300)
        summary = _clean_text(entry.findtext("atom:summary", "", ns), 2500)
        link = entry.findtext("atom:id", "", ns).strip()
        published = entry.findtext("atom:published", "", ns)[:10]
        authors = [
            _clean_text(a.findtext("atom:name", "", ns), 100)
            for a in entry.findall("atom:author", ns)
        ][:5]
        if not title or not summary:
            continue
        records.append(
            EvidenceRecord(
                sub_question_code=sub_question_code,
                source_type="academic",
                source_name="arXiv",
                title=title,
                url=link or None,
                snippet=summary[:450],
                full_excerpt=summary,
                content_hash=compute_content_hash(f"arxiv|{title}|{published}"),
                metadata={
                    "query": query,
                    "source_api": "arxiv",
                    "authors": authors,
                    "published": published,
                },
                credibility_tier="high",
                relevance_score=0.80,
            )
        )
    return records


async def search_arxiv(
    query: str, sub_question_code: str = "SQ-1", max_results: int = 3
) -> list[EvidenceRecord]:
    timeout = get_settings().web_timeout_sec
    url = "https://export.arxiv.org/api/query"
    params = {
        "search_query": f"all:{query}",
        "start": 0,
        "max_results": max_results,
        "sortBy": "relevance",
    }
    try:
        async with httpx.AsyncClient(timeout=timeout, headers=_HEADERS) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            return parse_arxiv_atom(resp.text, query, sub_question_code)
    except Exception:
        return []


def parse_crossref_json(data: dict[str, Any], query: str, sub_question_code: str) -> list[EvidenceRecord]:
    items = data.get("message", {}).get("items", [])
    records: list[EvidenceRecord] = []
    for item in items:
        titles = item.get("title") or []
        title = _clean_text(titles[0] if titles else "", 300)
        if not title:
            continue
        doi = item.get("DOI", "")
        url = f"https://doi.org/{doi}" if doi else item.get("URL")
        abstract = _clean_text(item.get("abstract", ""), 2000)
        # CrossRef abstracts sometimes contain JATS XML tags
        if "<" in abstract and ">" in abstract:
            import re

            abstract = re.sub(r"<[^>]+>", " ", abstract)
            abstract = _clean_text(abstract, 2000)
        container = (item.get("container-title") or [""])[0]
        year_parts = (item.get("issued", {}).get("date-parts") or [[None]])[0]
        year = year_parts[0] if year_parts else None
        authors = [
            f"{a.get('given', '')} {a.get('family', '')}".strip()
            for a in (item.get("author") or [])[:4]
        ]
        summary = abstract or f"Peer-reviewed work published in {container or 'journal'} ({year or 'n.d.'}) by {', '.join(authors) or 'unknown authors'}."
        records.append(
            EvidenceRecord(
                sub_question_code=sub_question_code,
                source_type="academic",
                source_name="CrossRef",
                title=title,
                url=url,
                snippet=summary[:450],
                full_excerpt=summary,
                content_hash=compute_content_hash(f"crossref|{doi or title}"),
                metadata={
                    "query": query,
                    "source_api": "crossref",
                    "doi": doi,
                    "journal": container,
                    "year": year,
                    "authors": authors,
                },
                credibility_tier="high",
                relevance_score=0.76,
            )
        )
    return records


async def search_crossref(
    query: str, sub_question_code: str = "SQ-1", max_results: int = 3
) -> list[EvidenceRecord]:
    timeout = get_settings().web_timeout_sec
    url = "https://api.crossref.org/works"
    params = {"query": query, "rows": max_results}
    try:
        async with httpx.AsyncClient(timeout=timeout, headers=_HEADERS) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
            return parse_crossref_json(resp.json(), query, sub_question_code)
    except Exception:
        return []


async def search_pubmed(
    query: str, sub_question_code: str = "SQ-1", max_results: int = 2
) -> list[EvidenceRecord]:
    timeout = get_settings().web_timeout_sec
    esearch = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esearch.fcgi"
    esummary = "https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi"
    try:
        async with httpx.AsyncClient(timeout=timeout, headers=_HEADERS) as client:
            sr = await client.get(
                esearch,
                params={"db": "pubmed", "term": query, "retmax": max_results, "retmode": "json"},
            )
            sr.raise_for_status()
            ids = sr.json().get("esearchresult", {}).get("idlist", [])
            if not ids:
                return []
            sm = await client.get(
                esummary,
                params={"db": "pubmed", "id": ",".join(ids), "retmode": "json"},
            )
            sm.raise_for_status()
            result_map = sm.json().get("result", {})
    except Exception:
        return []

    records: list[EvidenceRecord] = []
    for pmid in ids:
        doc = result_map.get(pmid)
        if not isinstance(doc, dict):
            continue
        title = _clean_text(doc.get("title"), 300)
        if not title:
            continue
        journal = doc.get("fulljournalname") or doc.get("source") or "PubMed"
        pubdate = doc.get("pubdate", "")
        authors = [a.get("name", "") for a in (doc.get("authors") or [])[:4]]
        snippet = f"{title} — Published in {journal} ({pubdate}). Authors: {', '.join(authors) or 'N/A'}."
        records.append(
            EvidenceRecord(
                sub_question_code=sub_question_code,
                source_type="academic",
                source_name="PubMed",
                title=title,
                url=f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/",
                snippet=snippet[:450],
                full_excerpt=snippet,
                content_hash=compute_content_hash(f"pubmed|{pmid}"),
                metadata={
                    "query": query,
                    "source_api": "pubmed",
                    "pmid": pmid,
                    "journal": journal,
                    "pubdate": pubdate,
                    "authors": authors,
                },
                credibility_tier="high",
                relevance_score=0.78,
            )
        )
    return records


async def gather_academic_evidence(
    query: str, sub_question_code: str, max_per_api: int = 2
) -> list[EvidenceRecord]:
    """Query Wikipedia, arXiv, CrossRef, and PubMed concurrently."""
    batches = await asyncio.gather(
        search_wikipedia(query, sub_question_code, max_results=max_per_api),
        search_arxiv(query, sub_question_code, max_results=max_per_api),
        search_crossref(query, sub_question_code, max_results=max_per_api),
        search_pubmed(query, sub_question_code, max_results=max_per_api),
        return_exceptions=True,
    )
    merged: list[EvidenceRecord] = []
    for batch in batches:
        if isinstance(batch, list):
            merged.extend(batch)
    return merged
