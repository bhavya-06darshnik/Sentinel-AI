"""Unit tests for academic XML/JSON parsers."""

from __future__ import annotations

from app.tools.academic import parse_arxiv_atom, parse_crossref_json
from app.tools.web import _normalize_search_url, web_search

ARXIV_SAMPLE = """<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <id>http://arxiv.org/abs/2401.00001v1</id>
    <published>2024-01-01T00:00:00Z</published>
    <title>Retrieval-Augmented Generation Benchmarks</title>
    <summary>We evaluate RAG versus long-context LLMs across multi-document QA tasks.</summary>
    <author><name>Jane Doe</name></author>
  </entry>
</feed>
"""


def test_parse_arxiv_atom():
    records = parse_arxiv_atom(ARXIV_SAMPLE, "RAG", "SQ-1")
    assert len(records) == 1
    assert records[0].source_name == "arXiv"
    assert records[0].credibility_tier == "high"
    assert records[0].url == "http://arxiv.org/abs/2401.00001v1"


def test_parse_crossref_json():
    payload = {
        "message": {
            "items": [
                {
                    "DOI": "10.1000/test123",
                    "title": ["Lifecycle Analysis of Offshore Wind"],
                    "container-title": ["Nature Energy"],
                    "issued": {"date-parts": [[2025]]},
                    "author": [{"given": "Alex", "family": "Smith"}],
                    "abstract": "<jats:p>Median emissions are 12 gCO2e/kWh.</jats:p>",
                }
            ]
        }
    }
    records = parse_crossref_json(payload, "offshore wind", "SQ-1")
    assert len(records) == 1
    assert records[0].url == "https://doi.org/10.1000/test123"
    assert "jats:" not in records[0].full_excerpt
    assert "12 gCO2e/kWh" in records[0].full_excerpt


def test_normalize_search_url_filters_relative_and_redirects():
    assert _normalize_search_url("/go/v1/AbvjJ0-o-redirect") is None
    assert _normalize_search_url("https://duckduckgo.com/go/v1/AbvjJ0") is None
    assert _normalize_search_url("ftp://example.com/file") is None
    assert _normalize_search_url("") is None
    assert _normalize_search_url("https://www.iea.org/reports/solar") == "https://www.iea.org/reports/solar"


async def test_web_search_drops_redirect_stubs(monkeypatch):
    def fake_ddgs(_query: str, _max_results: int):
        return [
            {"title": "Stub", "href": "/go/v1/xyz123", "body": "Should be skipped"},
            {"title": "Valid", "href": "https://www.nrel.gov/pv", "body": "Valid solar source."},
        ]

    monkeypatch.setattr("app.tools.web._sync_ddgs_search", fake_ddgs)
    results = await web_search("solar pv", max_results=5)
    assert len(results) == 1
    assert results[0]["url"] == "https://www.nrel.gov/pv"
