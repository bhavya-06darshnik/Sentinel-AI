"""FastAPI application entry point."""

from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api import (
    routes_evals,
    routes_health,
    routes_investigations,
    routes_session,
    routes_sources,
)
from app.config import get_settings
from app.db.database import init_db
from app.db.demo_seed import seed_demo_if_empty
from app.db.sessions import purge_expired_sessions, session_purge_loop


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings = get_settings()
    settings.resolved_data_dir.mkdir(parents=True, exist_ok=True)
    await init_db()
    await purge_expired_sessions()
    await seed_demo_if_empty()
    purge_task = asyncio.create_task(session_purge_loop())
    try:
        yield
    finally:
        purge_task.cancel()
        with suppress(asyncio.CancelledError):
            await purge_task


app = FastAPI(
    title="Agentic Intelligence & Investigation Platform",
    description="100% open-source multi-agent investigation engine powered by LangChain, LangGraph, and DeepEval.",
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(routes_health.router)
app.include_router(routes_session.router)
app.include_router(routes_investigations.router)
app.include_router(routes_sources.router)
app.include_router(routes_evals.router)


@app.get("/")
async def root() -> dict:
    return {
        "name": "Agentic Intelligence & Investigation Platform",
        "docs": "/docs",
        "health": "/api/health",
    }
