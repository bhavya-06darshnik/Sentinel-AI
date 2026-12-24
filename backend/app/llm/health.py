"""Health probe for Ollama / OpenAI-compatible provider and RAG backend."""

from __future__ import annotations

from typing import Any

import httpx

from app.config import get_settings, public_settings_dict


async def check_llm_health() -> dict[str, Any]:
    settings = get_settings()
    provider = settings.llm_provider
    reachable = False
    models: list[str] = []
    detail = ""

    if provider == "ollama":
        url = f"{settings.ollama_base_url.rstrip('/')}/api/tags"
        try:
            async with httpx.AsyncClient(timeout=3.0) as client:
                resp = await client.get(url)
                resp.raise_for_status()
                data = resp.json()
                models = [m.get("name", "") for m in data.get("models", []) if m.get("name")]
                reachable = True
                detail = (
                    f"Connected to Ollama ({len(models)} model(s) installed)"
                    if models
                    else "Connected to Ollama, but no models are pulled yet."
                )
        except Exception as exc:
            detail = f"Ollama not reachable at {settings.ollama_base_url}: {exc}"
    else:
        if not settings.openai_base_url:
            detail = "OPENAI_BASE_URL is not configured."
        else:
            url = f"{settings.openai_base_url.rstrip('/')}/models"
            headers = {}
            if settings.openai_api_key:
                headers["Authorization"] = f"Bearer {settings.openai_api_key}"
            try:
                async with httpx.AsyncClient(timeout=4.0) as client:
                    resp = await client.get(url, headers=headers)
                    if resp.status_code < 400:
                        data = resp.json()
                        models = [
                            m.get("id", "")
                            for m in data.get("data", [])
                            if isinstance(m, dict) and m.get("id")
                        ][:50]
                        reachable = True
                        detail = f"Connected to OpenAI-compatible endpoint ({len(models)} model(s))"
                    else:
                        detail = f"Endpoint responded HTTP {resp.status_code}"
            except Exception as exc:
                detail = f"OpenAI-compatible endpoint unreachable: {exc}"

    has_investigator = (
        any(m == settings.investigator_model or m.startswith(settings.investigator_model + ":") for m in models)
        if provider == "ollama"
        else reachable
    )
    has_embedding = (
        any(m == settings.embedding_model or m.startswith(settings.embedding_model + ":") for m in models)
        if provider == "ollama"
        else False
    )

    return {
        "status": "ok",
        "provider": provider,
        "llm_reachable": reachable,
        "llm_detail": detail,
        "installed_models": models,
        "investigator_model_ready": has_investigator,
        "embedding_model_ready": has_embedding,
        "rag_backend": "chroma+fts5" if has_embedding else "fts5",
        "settings": public_settings_dict(settings),
        "recommended_pulls": [
            f"ollama pull {settings.investigator_model}",
            f"ollama pull {settings.embedding_model}",
        ]
        if provider == "ollama" and not (has_investigator and has_embedding)
        else [],
    }
