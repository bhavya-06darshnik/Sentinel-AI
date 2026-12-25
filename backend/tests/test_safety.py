"""Tests for SSRF protection, path sanitization, and hashing."""

from __future__ import annotations

import pytest

from app.tools.safety import (
    UnsafeURLError,
    compute_content_hash,
    ensure_within_dir,
    sanitize_filename,
    sanitize_sql_identifier,
    validate_public_url,
)


@pytest.mark.parametrize(
    "bad_url",
    [
        "file:///etc/passwd",
        "ftp://example.com/data.txt",
        "http://localhost:8000/api/health",
        "http://127.0.0.1/admin",
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.5/secret",
        "http://192.168.1.1/router",
        "http://172.16.0.1/internal",
        "http://metadata.google.internal/computeMetadata/v1/",
        "http://service.local/status",
    ],
)
def test_validate_public_url_blocks_unsafe(bad_url: str):
    with pytest.raises(UnsafeURLError):
        validate_public_url(bad_url, resolve_dns=False)


def test_validate_public_url_allows_public_ip():
    assert validate_public_url("https://93.184.216.34/article", resolve_dns=False) == "https://93.184.216.34/article"


def test_sanitize_filename_strips_traversal():
    assert ".." not in sanitize_filename("../../etc/passwd")
    assert sanitize_filename("my report (final).pdf") == "my_report_final_.pdf"


def test_ensure_within_dir_blocks_escape(tmp_path):
    with pytest.raises(ValueError):
        ensure_within_dir(tmp_path / ".." / "escape.txt", tmp_path)


def test_sanitize_sql_identifier():
    assert sanitize_sql_identifier("2024 Revenue ($M)") == "c_2024_revenue_m"


def test_compute_content_hash_deterministic():
    assert compute_content_hash("Hello   world") == compute_content_hash("Hello world")
