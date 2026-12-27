"""Ephemeral private session endpoints (create, check, logout & hard wipe)."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request
from pydantic import BaseModel, Field

from app.db.sessions import (
    create_session,
    resolve_session,
    wipe_session,
)
from app.graph.runner import runner
from app.db import repository as repo

router = APIRouter(prefix="/api/session", tags=["session"])


class CreateSessionRequest(BaseModel):
    display_name: str = Field(..., min_length=1, max_length=48)
    passphrase: str = Field(default="", max_length=128)


def extract_session_token(request: Request, query_token: str | None = None) -> str | None:
    header_tok = request.headers.get("x-session-token")
    if header_tok and header_tok.strip():
        return header_tok.strip()
    if query_token and query_token.strip():
        return query_token.strip()
    return None


async def get_optional_session(
    request: Request, query_token: str | None = None
) -> dict | None:
    token = extract_session_token(request, query_token)
    if not token:
        return None
    return await resolve_session(token)


async def require_session(
    request: Request, query_token: str | None = None
) -> dict:
    sess = await get_optional_session(request, query_token)
    if not sess:
        raise HTTPException(
            status_code=401,
            detail="Private session required (or your 6-hour session expired). Please start a new private session.",
        )
    return sess


@router.post("")
async def start_private_session(body: CreateSessionRequest) -> dict:
    """Create a new isolated ephemeral workspace that auto-wipes after 6 hours."""
    return await create_session(body.display_name, body.passphrase)


@router.get("/me")
async def session_info(
    request: Request,
    session_token: str | None = Query(default=None),
) -> dict:
    sess = await get_optional_session(request, session_token)
    if not sess:
        raise HTTPException(status_code=401, detail="No active private session.")
    return sess


@router.post("/wipe")
async def logout_and_wipe(
    request: Request,
    session_token: str | None = Query(default=None),
) -> dict:
    """Cancel active jobs and hard-delete all data belonging to this session."""
    sess = await get_optional_session(request, session_token)
    if not sess:
        return {"wiped": True, "already_cleared": True}

    sid = sess["session_id"]
    # Cancel any in-flight investigations for this session before deleting rows
    for item in await repo.list_investigations(limit=100, session_id=sid, include_demo=False):
        await runner.cancel(item["id"])

    counts = await wipe_session(sid)
    return {"wiped": True, "deleted": counts}
