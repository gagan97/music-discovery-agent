"""Fetch user listening history from ListenBrainz and/or Last.fm."""

import logging
from collections import Counter
from typing import Any, Dict, List, Optional

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

LISTENBRAINZ_API = "https://api.listenbrainz.org/1"
LASTFM_API = "https://ws.audioscrobbler.com/2.0"


# ── helpers ───────────────────────────────────────────────────────────────────

def _top_n(counter: Counter, n: int = 10) -> List[str]:
    return [item for item, _ in counter.most_common(n)]


# ── ListenBrainz ──────────────────────────────────────────────────────────────

async def fetch_listenbrainz_history(
    username: str, count: int = 100
) -> Dict[str, Any]:
    """Return top artists and tracks from a ListenBrainz user's recent listens."""
    url = f"{LISTENBRAINZ_API}/user/{username}/listens"
    params = {"count": count}

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(url, params=params)
            resp.raise_for_status()
    except Exception as exc:
        logger.warning("ListenBrainz request failed for %s: %s", username, exc)
        return {"source": "listenbrainz", "artists": [], "tracks": [], "raw": []}

    listens = resp.json().get("payload", {}).get("listens", [])

    artist_counter: Counter = Counter()
    track_counter: Counter = Counter()

    for listen in listens:
        ti = listen.get("track_metadata", {})
        artist = ti.get("artist_name", "")
        track = ti.get("track_name", "")
        if artist:
            artist_counter[artist] += 1
        if track and artist:
            track_counter[f"{track} – {artist}"] += 1

    return {
        "source": "listenbrainz",
        "artists": _top_n(artist_counter),
        "tracks": _top_n(track_counter),
        "raw": listens,
    }


# ── Last.fm ───────────────────────────────────────────────────────────────────

async def fetch_lastfm_history(
    username: str, api_key: str, limit: int = 200
) -> Dict[str, Any]:
    """Return top artists and tracks from a Last.fm user's recent scrobbles."""
    params = {
        "method": "user.getrecenttracks",
        "user": username,
        "api_key": api_key,
        "format": "json",
        "limit": limit,
    }

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(LASTFM_API, params=params)
            resp.raise_for_status()
    except Exception as exc:
        logger.warning("Last.fm request failed for %s: %s", username, exc)
        return {"source": "lastfm", "artists": [], "tracks": [], "raw": []}

    tracks = (
        resp.json()
        .get("recenttracks", {})
        .get("track", [])
    )
    if isinstance(tracks, dict):
        tracks = [tracks]

    artist_counter: Counter = Counter()
    track_counter: Counter = Counter()

    for t in tracks:
        artist = t.get("artist", {}).get("#text", "")
        name = t.get("name", "")
        if artist:
            artist_counter[artist] += 1
        if name and artist:
            track_counter[f"{name} – {artist}"] += 1

    return {
        "source": "lastfm",
        "artists": _top_n(artist_counter),
        "tracks": _top_n(track_counter),
        "raw": tracks,
    }


# ── public API ────────────────────────────────────────────────────────────────

async def get_listening_history() -> Dict[str, Any]:
    """Fetch history from the best available source and return a unified dict."""
    if settings.listenbrainz_username:
        return await fetch_listenbrainz_history(settings.listenbrainz_username)

    if settings.lastfm_username and settings.lastfm_api_key:
        return await fetch_lastfm_history(settings.lastfm_username, settings.lastfm_api_key)

    logger.info("No music history source configured; returning empty history.")
    return {"source": "none", "artists": [], "tracks": [], "raw": []}


async def get_lastfm_top_tracks_india(api_key: str, limit: int = 50) -> List[str]:
    """Fetch geo top-tracks for India from Last.fm."""
    params = {
        "method": "geo.getTopTracks",
        "country": "india",
        "api_key": api_key,
        "format": "json",
        "limit": limit,
    }
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(LASTFM_API, params=params)
            resp.raise_for_status()
    except Exception as exc:
        logger.warning("Last.fm geo top tracks failed: %s", exc)
        return []

    tracks = resp.json().get("tracks", {}).get("track", [])
    return [
        f"{t.get('name', '')} – {t.get('artist', {}).get('name', '')}"
        for t in tracks
        if t.get("name")
    ]


async def get_lastfm_top_artists_india(api_key: str, limit: int = 20) -> List[str]:
    """Fetch geo top-artists for India from Last.fm."""
    params = {
        "method": "geo.getTopArtists",
        "country": "india",
        "api_key": api_key,
        "format": "json",
        "limit": limit,
    }
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(LASTFM_API, params=params)
            resp.raise_for_status()
    except Exception as exc:
        logger.warning("Last.fm geo top artists failed: %s", exc)
        return []

    artists = resp.json().get("topartists", {}).get("artist", [])
    return [a.get("name", "") for a in artists if a.get("name")]


async def get_lastfm_similar_tracks(
    track: str, artist: str, api_key: str, limit: int = 10
) -> List[str]:
    """Fetch similar tracks for a given track from Last.fm."""
    params = {
        "method": "track.getSimilar",
        "track": track,
        "artist": artist,
        "api_key": api_key,
        "format": "json",
        "limit": limit,
    }
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(LASTFM_API, params=params)
            resp.raise_for_status()
    except Exception as exc:
        logger.warning("Last.fm similar tracks failed: %s", exc)
        return []

    tracks = resp.json().get("similartracks", {}).get("track", [])
    return [
        f"{t.get('name', '')} – {t.get('artist', {}).get('name', '')}"
        for t in tracks
        if t.get("name")
    ]


async def get_lastfm_similar_artists(
    artist: str, api_key: str, limit: int = 10
) -> List[str]:
    """Fetch similar artists for a given artist from Last.fm."""
    params = {
        "method": "artist.getSimilar",
        "artist": artist,
        "api_key": api_key,
        "format": "json",
        "limit": limit,
    }
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(LASTFM_API, params=params)
            resp.raise_for_status()
    except Exception as exc:
        logger.warning("Last.fm similar artists failed: %s", exc)
        return []

    artists = resp.json().get("similarartists", {}).get("artist", [])
    return [a.get("name", "") for a in artists if a.get("name")]
