"""Pydantic request/response schemas."""

from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field


# ── Shared building block ─────────────────────────────────────────────────────

class Track(BaseModel):
    """A single recommended track with enough metadata to locate it anywhere."""

    position: int = Field(..., description="1-based position in the playlist")
    title: str
    artist: str
    album: Optional[str] = None
    year: Optional[str] = None
    genre: Optional[str] = None
    tags: List[str] = Field(default_factory=list)
    reason: Optional[str] = Field(None, description="Why this track was recommended")
    search_query: str = Field(
        ...,
        description="Ready-to-use search string for Navidrome / Plex / download tools",
    )


# ── /discovery ────────────────────────────────────────────────────────────────

class ListeningHistorySummary(BaseModel):
    source: str  # "listenbrainz" | "lastfm" | "none"
    top_artists: List[str] = Field(default_factory=list)
    top_tracks: List[str] = Field(default_factory=list)
    total_listens_fetched: int = 0


class TrendingContext(BaseModel):
    sources: List[str] = Field(default_factory=list)
    sample_trending_tracks: List[str] = Field(default_factory=list)


class DiscoveryResponse(BaseModel):
    user: Optional[str] = None
    generated_at: datetime
    listening_history_summary: ListeningHistorySummary
    trending_context: TrendingContext
    playlist: List[Track]


class TriggerResponse(BaseModel):
    status: str
    message: str


# ── /next-tracks ──────────────────────────────────────────────────────────────

class CurrentTrackRequest(BaseModel):
    title: str = Field(..., description="Title of the currently playing track")
    artist: str = Field(..., description="Artist of the currently playing track")
    album: Optional[str] = None
    genre: Optional[str] = None
    tags: List[str] = Field(default_factory=list)


class NextTracksResponse(BaseModel):
    current_track: CurrentTrackRequest
    suggestions: List[Track]
