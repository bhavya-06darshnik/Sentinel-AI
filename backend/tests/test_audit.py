"""Tests for deterministic citation auditor."""

from __future__ import annotations

from app.db.models import EvidenceRecord
from app.graph.audit import audit_report_citations


def _ev(eid: str, stype: str = "web", url: str = "https://example.com/a") -> EvidenceRecord:
    return EvidenceRecord(
        id=eid,
        source_type=stype,  # type: ignore[arg-type]
        source_name="Test",
        title=f"Title {eid}",
        url=url,
        snippet="Evidence snippet text.",
        content_hash=f"hash_{eid}",
    )


def test_audit_passes_valid_citations():
    ledger = [_ev("E-001", "web", "https://reuters.com/1"), _ev("E-002", "academic", "https://arxiv.org/1")]
    md = "## Executive Summary\nSolar PV emits roughly 41 gCO2e/kWh [E-001], whereas wind averages 12 gCO2e/kWh [E-002]."
    res = audit_report_citations(md, ledger)
    assert res.passed is True
    assert res.broken_citation_ids == []
    assert set(res.cited_evidence_ids) == {"E-001", "E-002"}


def test_audit_flags_broken_and_uncited():
    ledger = [_ev("E-001")]
    md = (
        "## Findings\n"
        "Claim references a hallucinated source [E-999]. "
        "According to a 2024 study, over 75 percent of deployments reported significant cost drops without citing anything."
    )
    res = audit_report_citations(md, ledger)
    assert res.passed is False
    assert "E-999" in res.broken_citation_ids
    assert res.uncited_sentence_count >= 1


def test_audit_ignores_evidence_ledger_appendix():
    ledger = [_ev("E-001"), _ev("E-002")]
    md = (
        "## Executive Summary\n"
        "According to a 2025 study, solar PV costs dropped by 20 percent without inline tags.\n\n"
        "---\n"
        "## Evidence Ledger Appendix\n\n"
        "| ID | Source Type | Source | Title | Tier | SQ | Hash |\n"
        "|---|---|---|---|---|---|---|\n"
        "| `E-001` | `web` | Test | Title 1 | `medium` | `SQ-1` | `abc` |\n"
        "| `E-002` | `web` | Test | Title 2 | `medium` | `SQ-1` | `def` |\n"
    )
    res = audit_report_citations(md, ledger)
    assert res.passed is False
    assert res.cited_evidence_ids == []
    assert set(res.unused_evidence_ids) == {"E-001", "E-002"}


def test_audit_handles_unicode_nonbreaking_hyphens():
    ledger = [_ev("E-005"), _ev("E-016")]
    md = "## Executive Summary\nSolar LCAs exist [E\u2011005], and wind data is tracked [E\u2011016]."
    res = audit_report_citations(md, ledger)
    assert res.passed is True
    assert set(res.cited_evidence_ids) == {"E-005", "E-016"}
    assert res.broken_citation_ids == []
