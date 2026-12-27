"""Health check and runtime settings routes."""

from __future__ import annotations

from fastapi import APIRouter

from app.config import get_settings, public_settings_dict, update_runtime_settings
from app.db.models import RuntimeSettingsUpdate
from app.llm.health import check_llm_health

router = APIRouter(prefix="/api", tags=["health"])


@router.get("/health")
async def health() -> dict:
    return await check_llm_health()


@router.get("/settings/runtime")
async def get_runtime_settings() -> dict:
    return public_settings_dict(get_settings())


@router.put("/settings/runtime")
async def put_runtime_settings(body: RuntimeSettingsUpdate) -> dict:
    updated = update_runtime_settings(body.model_dump(exclude_none=True))
    return public_settings_dict(updated)
