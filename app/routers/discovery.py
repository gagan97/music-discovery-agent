"""API router for music discovery endpoints.

Endpoints
---------
GET  /discovery         – Return the latest discovery playlist (cached or freshly generated).
POST /trigger-discovery – Kick off a background discovery cycle; /discovery will
                          return its result once ready.
"""

import asyncio
import logging
from datetime import datetime, timezone
from typing import Optional

from fastapi import APIRouter, BackgroundTasks, HTTPException, Query

from app.models.schemas import DiscoveryResponse, TriggerResponse
from app.services.discovery_service import run_discovery

logger = logging.getLogger(__name__)
router = APIRouter(tags=["discovery"])

# ── In-memory cache ───────────────────────────────────────────────────────────
# Keyed by username (or "__default__").  Stores the last completed result and a
# flag that indicates whether a background task is currently running.

_cache: dict = {}          # username -> DiscoveryResponse
_running: set = set()      # usernames with an in-flight background task


async def _background_discovery(user: Optional[str]) -> None:
    key = user or "__default__"
    _running.add(key)
    try:
        result = await run_discovery(user)
        _cache[key] = result
        logger.info("Background discovery completed for user=%s", key)
    except Exception as exc:
        logger.error("Background discovery failed for user=%s: %s", key, exc)
    finally:
        _running.discard(key)


# ── Routes ────────────────────────────────────────────────────────────────────

@router.post(
    "/trigger-discovery",
    response_model=TriggerResponse,
    summary="Trigger a background discovery cycle",
)
async def trigger_discovery(
    background_tasks: BackgroundTasks,
    user: Optional[str] = Query(None, description="Override the configured username"),
) -> TriggerResponse:
    """Start a background discovery pipeline.

    The result will be cached and returned by the next call to ``GET /discovery``.
    If a pipeline for this user is already running the request is acknowledged but
    no duplicate task is started.
    """
    key = user or "__default__"
    if key in _running:
        return TriggerResponse(
            status="already_running",
            message=f"A discovery pipeline is already running for user '{key}'.",
        )
    background_tasks.add_task(_background_discovery, user)
    return TriggerResponse(
        status="triggered",
        message=(
            f"Discovery pipeline started for user '{key}'. "
            "Call GET /discovery to retrieve results once ready."
        ),
    )


@router.get(
    "/discovery",
    response_model=DiscoveryResponse,
    summary="Get personalised discovery playlist",
)
async def get_discovery(
    user: Optional[str] = Query(None, description="Override the configured username"),
    fresh: bool = Query(
        False,
        description="Force a synchronous fresh run even if a cached result exists",
    ),
) -> DiscoveryResponse:
    """Return a 50-track personalised discovery playlist.

    * If a pre-computed result is cached it is returned immediately.
    * Pass ``?fresh=true`` to force a synchronous re-run.
    * If no cached result exists a synchronous run is performed on the fly.
    """
    key = user or "__default__"

    if not fresh and key in _cache:
        return _cache[key]

    try:
        result = await run_discovery(user)
    except Exception as exc:
        logger.exception("Discovery failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"Discovery failed: {exc}") from exc

    _cache[key] = result
    return result
