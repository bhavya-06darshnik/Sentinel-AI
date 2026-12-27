"""Hybrid open-source/free LLM and embedding factory with request-scoped BYOK overrides."""

from __future__ import annotations

from contextvars import ContextVar, Token
from dataclasses import dataclass
from typing import Literal

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_ollama import ChatOllama, OllamaEmbeddings
from langchain_openai import ChatOpenAI

from app.config import get_settings

ModelRole = Literal["investigator", "fast", "judge"]

_THINKING_MODEL_PREFIXES = ("qwen3", "deepseek-r1", "qwq")


@dataclass(frozen=True)
class BYOKOverride:
    """Ephemeral per-request Bring-Your-Own-Key credentials (never persisted on server)."""

    api_key: str
    base_url: str = "https://api.groq.com/openai/v1"
    model: str = ""
    fast_model: str = ""


_BYOK_CTX: ContextVar[BYOKOverride | None] = ContextVar("byok_override", default=None)


def set_byok_override(override: BYOKOverride | None) -> Token[BYOKOverride | None]:
    return _BYOK_CTX.set(override)


def reset_byok_override(token: Token[BYOKOverride | None]) -> None:
    _BYOK_CTX.reset(token)


def get_byok_override() -> BYOKOverride | None:
    return _BYOK_CTX.get()


def _is_thinking_model(model_name: str) -> bool:
    lowered = (model_name or "").strip().lower()
    return any(lowered.startswith(prefix) for prefix in _THINKING_MODEL_PREFIXES)


def get_model_name(role: ModelRole = "investigator") -> str:
    byok = _BYOK_CTX.get()
    if byok is not None:
        if role == "fast":
            return byok.fast_model or byok.model or get_settings().fast_model
        return byok.model or get_settings().investigator_model

    settings = get_settings()
    if role == "fast":
        return settings.fast_model or settings.investigator_model
    if role == "judge":
        return settings.judge_model or settings.investigator_model
    return settings.investigator_model


def get_chat_model(role: ModelRole = "investigator", temperature: float = 0.0) -> BaseChatModel:
    """Return a chat model using BYOK headers (if set), OpenAI-compatible env, or local Ollama."""
    byok = _BYOK_CTX.get()
    if byok is not None and byok.api_key:
        model_name = get_model_name(role)
        return ChatOpenAI(
            model=model_name,
            base_url=byok.base_url or "https://api.groq.com/openai/v1",
            api_key=byok.api_key,
            temperature=temperature,
            max_tokens=4096,
            timeout=120,
            max_retries=2,
        )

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
            max_tokens=4096,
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
    if _BYOK_CTX.get() is not None:
        return None
    settings = get_settings()
    if settings.llm_provider != "ollama" or not settings.embedding_model:
        return None
    return OllamaEmbeddings(
        model=settings.embedding_model,
        base_url=settings.ollama_base_url,
    )
