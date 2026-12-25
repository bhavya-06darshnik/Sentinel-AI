"""Hybrid open-source/free LLM and embedding factory."""

from __future__ import annotations

from typing import Literal

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_ollama import ChatOllama, OllamaEmbeddings
from langchain_openai import ChatOpenAI

from app.config import get_settings

ModelRole = Literal["investigator", "fast", "judge"]


def get_model_name(role: ModelRole = "investigator") -> str:
    settings = get_settings()
    if role == "fast":
        return settings.fast_model or settings.investigator_model
    if role == "judge":
        return settings.judge_model or settings.investigator_model
    return settings.investigator_model


_THINKING_MODEL_PREFIXES = ("qwen3", "deepseek-r1", "qwq")


def _is_thinking_model(model_name: str) -> bool:
    lowered = (model_name or "").strip().lower()
    return any(lowered.startswith(prefix) for prefix in _THINKING_MODEL_PREFIXES)


def get_chat_model(role: ModelRole = "investigator", temperature: float = 0.0) -> BaseChatModel:
    """Return a chat model configured for local Ollama or an OpenAI-compatible free endpoint."""
    settings = get_settings()
    model_name = get_model_name(role)

    if settings.llm_provider == "openai_compatible":
        if not settings.openai_base_url:
            raise ValueError(
                "LLM_PROVIDER is 'openai_compatible' but OPENAI_BASE_URL is empty."
            )
        return ChatOpenAI(
            model=model_name,
            base_url=settings.openai_base_url,
            api_key=settings.openai_api_key or "not-needed",
            temperature=temperature,
            timeout=120,
            max_retries=2,
        )

    kwargs: dict[str, object] = {
        "model": model_name,
        "base_url": settings.ollama_base_url,
        "temperature": temperature,
        "num_ctx": 8192,
        "keep_alive": "10m",
    }
    # Disable hidden <think> chain-of-thought on reasoning models to avoid multi-minute stalls.
    if _is_thinking_model(model_name):
        kwargs["reasoning"] = False

    return ChatOllama(**kwargs)  # type: ignore[arg-type]


def get_ollama_embeddings() -> OllamaEmbeddings | None:
    """Return an OllamaEmbeddings client when configured, otherwise None."""
    settings = get_settings()
    if settings.llm_provider != "ollama" or not settings.embedding_model:
        return None
    return OllamaEmbeddings(
        model=settings.embedding_model,
        base_url=settings.ollama_base_url,
    )
