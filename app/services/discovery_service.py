"""Core discovery service: orchestrates history, trending, RAG and LLM calls."""

import json
import logging
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from app.config import settings
from app.models.schemas import (
    CurrentTrackRequest,
    DiscoveryResponse,
    ListeningHistorySummary,
    NextTracksResponse,
    Track,
    TrendingContext,
)
from app.services import listening_history as lh_service
from app.services import rag_service
from app.services import trending as trending_service
from app.services.llm.factory import get_llm_provider

logger = logging.getLogger(__name__)


# ── Prompt builders ───────────────────────────────────────────────────────────

def _build_discovery_prompt(
    history: Dict[str, Any],
    trending: Dict[str, Any],
    rag_history: List[str],
    rag_trending: List[str],
) -> str:
    top_artists = history.get("artists", [])[:15]
    top_tracks = history.get("tracks", [])[:15]
    trending_tracks = trending.get("tracks", [])[:40]

    sections = [
        "You are a music discovery AI similar to Spotify Discover Weekly.",
        "",
        "## User's Listening Profile",
        f"- Favourite artists: {', '.join(top_artists) if top_artists else 'Unknown'}",
        f"- Recently played tracks: {', '.join(top_tracks) if top_tracks else 'Unknown'}",
    ]

    if rag_history:
        sections += [
            "",
            "## Additional tracks from listening history (via semantic search)",
            "\n".join(f"  - {t}" for t in rag_history),
        ]

    sections += [
        "",
        "## Currently Trending in India",
        f"Sources: {', '.join(trending.get('sources', [])) or 'none'}",
        "\n".join(f"  - {t}" for t in trending_tracks) if trending_tracks else "  No data available.",
    ]

    if rag_trending:
        sections += [
            "",
            "## Related trending tracks (via semantic search)",
            "\n".join(f"  - {t}" for t in rag_trending),
        ]

    sections += [
        "",
        "## Task",
        "Create a personalised discovery playlist of exactly 50 tracks.",
        "Mix familiar artists with new discoveries. Include both Indian and",
        "international music. Blend some trending tracks with hidden gems.",
        "",
        "Respond with a valid JSON array named 'playlist'. Each element must have:",
        '  "position" (int, 1-50),',
        '  "title" (string),',
        '  "artist" (string),',
        '  "album" (string or null),',
        '  "year" (string or null),',
        '  "genre" (string or null),',
        '  "tags" (array of strings),',
        '  "reason" (string – why this track suits the user),',
        '  "search_query" (string – "<title> <artist>" ready for search)',
        "",
        "Return ONLY the JSON object, no markdown fences, no explanation.",
        '{ "playlist": [ ... ] }',
    ]

    return "\n".join(sections)


def _build_next_tracks_prompt(
    current: CurrentTrackRequest,
    rag_history: List[str],
    rag_trending: List[str],
) -> str:
    sections = [
        "You are a smart music DJ assistant.",
        "",
        "## Currently Playing",
        f"Title: {current.title}",
        f"Artist: {current.artist}",
        f"Album: {current.album or 'Unknown'}",
        f"Genre: {current.genre or 'Unknown'}",
        f"Tags: {', '.join(current.tags) if current.tags else 'none'}",
    ]

    if rag_history:
        sections += [
            "",
            "## User's related listening history",
            "\n".join(f"  - {t}" for t in rag_history),
        ]

    if rag_trending:
        sections += [
            "",
            "## Related trending tracks",
            "\n".join(f"  - {t}" for t in rag_trending),
        ]

    sections += [
        "",
        "## Task",
        "Suggest exactly 10 tracks that would play well after the current track.",
        "Consider tempo, mood, genre, and artist similarity.",
        "Mix known favourites with new discoveries.",
        "",
        "Respond with a valid JSON object with a 'suggestions' array. Each element:",
        '  "position" (int, 1-10),',
        '  "title" (string),',
        '  "artist" (string),',
        '  "album" (string or null),',
        '  "year" (string or null),',
        '  "genre" (string or null),',
        '  "tags" (array of strings),',
        '  "reason" (string – why this track fits here),',
        '  "search_query" (string – "<title> <artist>")',
        "",
        "Return ONLY the JSON object, no markdown fences, no explanation.",
        '{ "suggestions": [ ... ] }',
    ]

    return "\n".join(sections)


# ── JSON parsing ──────────────────────────────────────────────────────────────

def _extract_json(raw: str) -> Dict[str, Any]:
    """Extract the first JSON object from *raw*, stripping markdown fences."""
    # Remove ```json ... ``` or ``` ... ``` fences
    cleaned = re.sub(r"```(?:json)?", "", raw).strip()
    # Find first { ... }
    match = re.search(r"\{.*\}", cleaned, re.DOTALL)
    if match:
        return json.loads(match.group())
    raise ValueError(f"No JSON object found in LLM response:\n{raw[:300]}")


def _parse_tracks(raw_list: List[Dict[str, Any]], expected: int) -> List[Track]:
    tracks = []
    for i, item in enumerate(raw_list[:expected], start=1):
        try:
            title = str(item.get("title") or "Unknown")
            artist = str(item.get("artist") or "Unknown")
            tracks.append(
                Track(
                    position=item.get("position", i),
                    title=title,
                    artist=artist,
                    album=item.get("album"),
                    year=str(item.get("year")) if item.get("year") else None,
                    genre=item.get("genre"),
                    tags=item.get("tags", []),
                    reason=item.get("reason"),
                    search_query=item.get("search_query", f"{title} {artist}"),
                )
            )
        except Exception as exc:
            logger.warning("Skipping malformed track %d: %s", i, exc)
    return tracks


# ── Public service functions ──────────────────────────────────────────────────

async def run_discovery(user: Optional[str] = None) -> DiscoveryResponse:
    """Full discovery pipeline: history → trending → RAG → LLM → response."""
    # 1. Gather data
    history = await lh_service.get_listening_history()
    trending = await trending_service.get_trending_tracks()

    # 2. RAG: persist and query
    rag_service.upsert_listening_history(history)
    rag_service.upsert_trending_tracks(trending)

    query_seed = " ".join(history.get("artists", [])[:5])
    rag_hist = rag_service.query_similar_history(query_seed or "popular music", 10)
    rag_trend = rag_service.query_similar_trending(query_seed or "popular music", 10)

    # 3. Build prompt and call LLM
    prompt = _build_discovery_prompt(history, trending, rag_hist, rag_trend)
    llm = get_llm_provider()
    raw_response = await llm.generate(prompt)

    # 4. Parse tracks
    try:
        parsed = _extract_json(raw_response)
        playlist = _parse_tracks(parsed.get("playlist", []), 50)
    except Exception as exc:
        logger.error("Failed to parse LLM discovery response: %s", exc)
        playlist = []

    # 5. Build response
    return DiscoveryResponse(
        user=user or settings.listenbrainz_username or settings.lastfm_username,
        generated_at=datetime.now(timezone.utc),
        listening_history_summary=ListeningHistorySummary(
            source=history.get("source", "none"),
            top_artists=history.get("artists", [])[:10],
            top_tracks=history.get("tracks", [])[:10],
            total_listens_fetched=len(history.get("raw", [])),
        ),
        trending_context=TrendingContext(
            sources=trending.get("sources", []),
            sample_trending_tracks=trending.get("tracks", [])[:10],
        ),
        playlist=playlist,
    )


async def run_next_tracks(current: CurrentTrackRequest) -> NextTracksResponse:
    """Suggest next 10 tracks for a given currently-playing track."""
    query = f"{current.title} {current.artist}"

    # RAG enrichment
    rag_hist = rag_service.query_similar_history(query, 8)
    rag_trend = rag_service.query_similar_trending(query, 8)

    # Last.fm similar tracks as extra context
    similar_lastfm: List[str] = []
    if settings.lastfm_api_key:
        similar_lastfm = await lh_service.get_lastfm_similar_tracks(
            current.title, current.artist, settings.lastfm_api_key, limit=10
        )

    # Merge similar tracks into rag_hist for the prompt
    if similar_lastfm:
        rag_hist = list(dict.fromkeys(similar_lastfm + rag_hist))[:10]

    prompt = _build_next_tracks_prompt(current, rag_hist, rag_trend)
    llm = get_llm_provider()
    raw_response = await llm.generate(prompt)

    try:
        parsed = _extract_json(raw_response)
        suggestions = _parse_tracks(parsed.get("suggestions", []), 10)
    except Exception as exc:
        logger.error("Failed to parse LLM next-tracks response: %s", exc)
        suggestions = []

    return NextTracksResponse(current_track=current, suggestions=suggestions)
