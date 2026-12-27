"""Deterministic citation traceability and source-diversity auditor."""

from __future__ import annotations

import re

from app.db.models import AuditResult, EvidenceRecord
from app.tools.safety import extract_domain

_CITATION_TAG_RE = re.compile(r"\[?(E-\d{3,})\]?")
_UNICODE_DASH_RE = re.compile(r"[\u2010-\u2015\u2212]")
_SENTENCE_SPLIT_RE = re.compile(r"(?<=[.!?])\s+")
_APPENDIX_HEADING_RE = re.compile(
    r"^\s*##\s+Evidence Ledger Appendix\b.*$",
    re.IGNORECASE | re.MULTILINE,
)


def _normalize_dashes(text: str) -> str:
    """Normalize Unicode dashes (e.g. U+2011 non-breaking hyphen in E‑005) to ASCII '-'."""
    return _UNICODE_DASH_RE.sub("-", text or "")


def _strip_appendix(report_markdown: str) -> str:
    """Exclude the auto-appended Evidence Ledger Appendix so table rows don't count as citations."""
    text = _normalize_dashes(report_markdown)
    match = _APPENDIX_HEADING_RE.search(text)
    if match:
        return text[: match.start()].rstrip()
    return text


def _is_factual_candidate(line: str) -> bool:
    s = line.strip()
    if len(s) < 45:
        return False
    if s.startswith(("#", "|", "---", "```", ">", "*", "-", "1.", "2.", "3.")):
        # Allow long bullet points if they aren't headings/separators
        if s.startswith(("- ", "* ")) and len(s) >= 60:
            return True
        return False
    if s.lower().startswith(("this report", "overall,", "in summary", "note:", "scope:")):
        return False
    return True


def audit_report_citations(
    report_markdown: str, evidence_ledger: list[EvidenceRecord]
) -> AuditResult:
    """Deterministically verify inline [E-xxx] citations against the canonical Evidence Ledger."""
    body_markdown = _strip_appendix(report_markdown)
    valid_ids = {ev.id for ev in evidence_ledger if ev.id}
    cited_matches = _CITATION_TAG_RE.findall(body_markdown)
    cited_unique = sorted(set(cited_matches))

    valid_cited = [cid for cid in cited_unique if cid in valid_ids]
    broken_ids = [cid for cid in cited_unique if cid not in valid_ids]
    unused_ids = sorted(valid_ids - set(valid_cited))

    # Source diversity metrics
    source_type_counts: dict[str, int] = {}
    domains: set[str] = set()
    for ev in evidence_ledger:
        source_type_counts[ev.source_type] = source_type_counts.get(ev.source_type, 0) + 1
        dom = extract_domain(ev.url)
        if dom:
            domains.add(dom)
        elif ev.source_type in {"local_doc", "sql"}:
            domains.add(ev.source_name)

    # Heuristic check for uncited factual sentences in prose sections
    uncited_samples: list[str] = []
    uncited_count = 0
    in_code_block = False
    for line in body_markdown.splitlines():
        stripped = line.strip()
        if stripped.startswith("```"):
            in_code_block = not in_code_block
            continue
        if in_code_block or not _is_factual_candidate(stripped):
            continue
        for sent in _SENTENCE_SPLIT_RE.split(stripped):
            sent = sent.strip()
            if len(sent) < 55:
                continue
            if not _CITATION_TAG_RE.search(sent):
                # Treat sentences with digits/years/percentages/named findings as stronger factual candidates
                if any(ch.isdigit() for ch in sent) or any(
                    kw in sent.lower()
                    for kw in ("according", "found", "showed", "reported", "evidence", "study", "data", "percent", "indicated")
                ):
                    uncited_count += 1
                    if len(uncited_samples) < 5:
                        uncited_samples.append(sent[:180])

    # Coverage & diversity score
    total_factual_proxy = max(1, len(valid_cited) + uncited_count)
    citation_coverage = round(min(1.0, len(valid_cited) / total_factual_proxy), 3) if valid_ids else 0.0
    type_diversity = min(1.0, len(source_type_counts) / 3.0)
    domain_diversity = min(1.0, len(domains) / 5.0)
    diversity_score = round(0.5 * type_diversity + 0.5 * domain_diversity, 3)

    warnings: list[str] = []
    if broken_ids:
        warnings.append(f"Report references {len(broken_ids)} unknown citation ID(s): {', '.join(broken_ids[:6])}")
    if uncited_count > 0:
        warnings.append(f"Detected {uncited_count} factual sentence(s) without an inline [E-xxx] citation.")
    if len(evidence_ledger) == 0:
        warnings.append("No evidence records were retrieved for this investigation.")
    elif len(valid_cited) == 0:
        warnings.append("Report does not cite any evidence records from the ledger.")
    if len(source_type_counts) == 1 and len(evidence_ledger) > 2:
        warnings.append("All evidence comes from a single source type; diversity is limited.")

    passed = len(broken_ids) == 0 and len(valid_cited) > 0

    return AuditResult(
        total_evidence=len(evidence_ledger),
        cited_evidence_ids=valid_cited,
        broken_citation_ids=broken_ids,
        unused_evidence_ids=unused_ids,
        uncited_sentence_count=uncited_count,
        uncited_sentence_samples=uncited_samples,
        citation_coverage=citation_coverage,
        source_type_counts=source_type_counts,
        unique_domains=len(domains),
        diversity_score=diversity_score,
        passed=passed,
        warnings=warnings,
    )
