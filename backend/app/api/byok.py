"""Request-scoped Bring-Your-Own-Key (BYOK) header extraction.

Visitor API keys travel exclusively via HTTPS headers into a per-task ContextVar
and are never logged or persisted to SQLite.
"""

from __future__ import annotations

from fastapi import Request

from app.llm.factory import BYOKOverride

_DEFAULT_BYOK_BASE_URL = "https://api.groq.com/openai/v1"


def extract_byok(request: Request) -> BYOKOverride | None:
    api_key = (request.headers.get("x-byok-api-key") or "").strip()
    if not api_key:
        return None
    base_url = (request.headers.get("x-byok-base-url") or "").strip() or _DEFAULT_BYOK_BASE_URL
    model = (request.headers.get("x-byok-model") or "").strip()
    fast_model = (request.headers.get("x-byok-fast-model") or "").strip()
    return BYOKOverride(
        api_key=api_key,
        base_url=base_url,
        model=model,
        fast_model=fast_model,
    )
