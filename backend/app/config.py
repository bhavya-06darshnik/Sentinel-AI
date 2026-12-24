"""Central application configuration backed by environment variables and .env."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Any, Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(REPO_ROOT / ".env"), ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # LLM Provider
    llm_provider: Literal["ollama", "openai_compatible"] = "ollama"
    ollama_base_url: str = "http://localhost:11434"
    openai_base_url: str = ""
    openai_api_key: str = ""

    # Model slots
    investigator_model: str = "qwen3:8b"
    fast_model: str = "llama3.2:3b"
    judge_model: str = "qwen3:8b"
    embedding_model: str = "nomic-embed-text"

    # Investigation defaults & limits
    max_iterations: int = Field(default=2, ge=1, le=5)
    max_sub_questions: int = Field(default=5, ge=1, le=8)
    max_results_per_source: int = Field(default=5, ge=1, le=12)
    max_upload_mb: int = Field(default=25, ge=1, le=100)
    web_timeout_sec: int = Field(default=12, ge=2, le=60)
    sql_timeout_sec: int = Field(default=3, ge=1, le=15)
    sql_max_rows: int = Field(default=200, ge=10, le=1000)

    # Storage paths
    data_dir: str = "data"

    # Server
    backend_host: str = "127.0.0.1"
    backend_port: int = 8000
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    @property
    def resolved_data_dir(self) -> Path:
        p = Path(self.data_dir)
        if not p.is_absolute():
            p = REPO_ROOT / p
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def platform_db_path(self) -> Path:
        return self.resolved_data_dir / "platform.db"

    @property
    def checkpoint_db_path(self) -> Path:
        return self.resolved_data_dir / "checkpoints.db"

    @property
    def chroma_dir(self) -> Path:
        p = self.resolved_data_dir / "chroma"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def uploads_dir(self) -> Path:
        p = self.resolved_data_dir / "uploads"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def datasets_dir(self) -> Path:
        p = self.uploads_dir / "datasets"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def documents_dir(self) -> Path:
        p = self.uploads_dir / "documents"
        p.mkdir(parents=True, exist_ok=True)
        return p

    @property
    def runtime_settings_path(self) -> Path:
        return self.resolved_data_dir / "runtime_settings.json"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


_MUTABLE_KEYS = {
    "llm_provider",
    "ollama_base_url",
    "openai_base_url",
    "investigator_model",
    "fast_model",
    "judge_model",
    "embedding_model",
    "max_iterations",
    "max_sub_questions",
    "max_results_per_source",
    "web_timeout_sec",
    "sql_timeout_sec",
    "sql_max_rows",
}


def _load_runtime_overrides(settings: Settings) -> Settings:
    path = settings.runtime_settings_path
    if not path.exists():
        return settings
    try:
        overrides = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(overrides, dict):
            valid = {k: v for k, v in overrides.items() if k in _MUTABLE_KEYS and v is not None}
            if valid:
                return settings.model_copy(update=valid)
    except Exception:
        pass
    return settings


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return _load_runtime_overrides(Settings())


def update_runtime_settings(patch: dict[str, Any]) -> Settings:
    """Persist non-secret runtime settings overrides and reload cached settings."""
    current = get_settings()
    filtered = {k: v for k, v in patch.items() if k in _MUTABLE_KEYS and v is not None}
    existing: dict[str, Any] = {}
    if current.runtime_settings_path.exists():
        try:
            existing = json.loads(current.runtime_settings_path.read_text(encoding="utf-8"))
        except Exception:
            existing = {}
    existing.update(filtered)
    current.runtime_settings_path.write_text(
        json.dumps(existing, indent=2), encoding="utf-8"
    )
    get_settings.cache_clear()
    return get_settings()


def public_settings_dict(settings: Settings) -> dict[str, Any]:
    """Return safe settings representation with API keys masked."""
    return {
        "llm_provider": settings.llm_provider,
        "ollama_base_url": settings.ollama_base_url,
        "openai_base_url": settings.openai_base_url,
        "openai_api_key_set": bool(settings.openai_api_key),
        "investigator_model": settings.investigator_model,
        "fast_model": settings.fast_model,
        "judge_model": settings.judge_model,
        "embedding_model": settings.embedding_model,
        "max_iterations": settings.max_iterations,
        "max_sub_questions": settings.max_sub_questions,
        "max_results_per_source": settings.max_results_per_source,
        "web_timeout_sec": settings.web_timeout_sec,
        "sql_timeout_sec": settings.sql_timeout_sec,
        "sql_max_rows": settings.sql_max_rows,
    }
