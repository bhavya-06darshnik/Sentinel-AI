"""Shared pytest fixtures isolating DB/data paths to a temp directory."""

from __future__ import annotations

import pytest

from app import config
from app.db.database import init_db


@pytest.fixture
async def temp_data_dir(tmp_path, monkeypatch):
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    monkeypatch.setenv("LLM_PROVIDER", "ollama")
    config.get_settings.cache_clear()
    await init_db()
    yield tmp_path
    config.get_settings.cache_clear()
