"""Security helpers: SSRF URL validation, path sanitization, and content hashing."""

from __future__ import annotations

import hashlib
import ipaddress
import re
import socket
from pathlib import Path
from urllib.parse import urlparse

ALLOWED_SCHEMES = {"http", "https"}
ALLOWED_DOC_EXTENSIONS = {".pdf", ".md", ".txt", ".csv"}
ALLOWED_DATASET_EXTENSIONS = {".csv", ".sqlite", ".db"}

_FILENAME_SAFE_RE = re.compile(r"[^A-Za-z0-9._-]+")
_BLOCKED_HOSTNAMES = {"localhost", "localhost.localdomain", "metadata.google.internal"}


class UnsafeURLError(ValueError):
    """Raised when a URL fails SSRF validation."""


def compute_content_hash(text: str) -> str:
    """Return a deterministic SHA-256 hex digest for provenance tracking."""
    normalized = " ".join((text or "").split()).encode("utf-8")
    return hashlib.sha256(normalized).hexdigest()[:16]


def compute_bytes_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _is_public_ip(ip_str: str) -> bool:
    ip = ipaddress.ip_address(ip_str)
    return not (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_public_url(url: str, *, resolve_dns: bool = True) -> str:
    """Validate that a URL is an external http(s) endpoint safe from SSRF."""
    raw = (url or "").strip()
    parsed = urlparse(raw)
    if parsed.scheme.lower() not in ALLOWED_SCHEMES:
        raise UnsafeURLError(f"Blocked URL scheme '{parsed.scheme}'. Only http/https allowed.")
    host = (parsed.hostname or "").strip().lower()
    if not host:
        raise UnsafeURLError("URL is missing a hostname.")
    if host in _BLOCKED_HOSTNAMES or host.endswith(".local") or host.endswith(".internal"):
        raise UnsafeURLError(f"Blocked internal hostname '{host}'.")

    # Reject direct private/loopback IP literals immediately
    parsed_ip = None
    try:
        parsed_ip = ipaddress.ip_address(host)
    except ValueError:
        pass
    if parsed_ip is not None:
        if not _is_public_ip(host):
            raise UnsafeURLError(f"Blocked non-public IP address '{host}'.")
        return raw

    if resolve_dns:
        try:
            infos = socket.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80))
        except socket.gaierror as exc:
            raise UnsafeURLError(f"Could not resolve hostname '{host}': {exc}") from exc
        if not infos:
            raise UnsafeURLError(f"No DNS records found for '{host}'.")
        for info in infos:
            ip_str = info[4][0]
            if not _is_public_ip(ip_str):
                raise UnsafeURLError(f"Hostname '{host}' resolves to blocked IP '{ip_str}'.")

    return raw


def extract_domain(url: str | None) -> str:
    if not url:
        return ""
    try:
        return (urlparse(url).hostname or "").lower().removeprefix("www.")
    except Exception:
        return ""


def sanitize_filename(filename: str) -> str:
    name = Path(filename or "file").name
    cleaned = _FILENAME_SAFE_RE.sub("_", name).strip("._")
    return cleaned[:120] or "upload"


def ensure_within_dir(path: Path, root: Path) -> Path:
    resolved_root = root.resolve()
    resolved_target = path.resolve()
    try:
        resolved_target.relative_to(resolved_root)
    except ValueError as exc:
        raise ValueError(f"Path '{resolved_target}' escapes allowed directory '{resolved_root}'.") from exc
    return resolved_target


def sanitize_sql_identifier(name: str, fallback: str = "col") -> str:
    cleaned = re.sub(r"[^A-Za-z0-9_]+", "_", (name or "").strip().lower()).strip("_")
    if not cleaned:
        cleaned = fallback
    if cleaned[0].isdigit():
        cleaned = f"c_{cleaned}"
    return cleaned[:64]
