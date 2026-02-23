"""API router for the next-tracks endpoint.

Endpoint
--------
POST /next-tracks  – Given the currently playing track, suggest the next 10 tracks.
"""

import logging

from fastapi import APIRouter, HTTPException

from app.models.schemas import CurrentTrackRequest, NextTracksResponse
from app.services.discovery_service import run_next_tracks

logger = logging.getLogger(__name__)
router = APIRouter(tags=["next-tracks"])


@router.post(
    "/next-tracks",
    response_model=NextTracksResponse,
    summary="Get next 10 track suggestions for the currently playing track",
)
async def next_tracks(current: CurrentTrackRequest) -> NextTracksResponse:
    """Accept the currently playing track and return 10 contextual suggestions.

    The response includes full track metadata so that the caller can search for
    each track in Navidrome, Plex, or any download tool.
    """
    try:
        return await run_next_tracks(current)
    except Exception as exc:
        logger.exception("Next-tracks failed: %s", exc)
        raise HTTPException(status_code=500, detail=f"Next-tracks failed: {exc}") from exc
