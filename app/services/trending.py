"""Fetch currently trending tracks from multiple sources."""

import logging
from typing import Any, Dict, List, Optional

import httpx

from app.config import settings

logger = logging.getLogger(__name__)

SPOTIFY_AUTH_URL = "https://accounts.spotify.com/api/token"
SPOTIFY_API_URL = "https://api.spotify.com/v1"


# ── Spotify helpers ───────────────────────────────────────────────────────────

async def _get_spotify_access_token(client_id: str, client_secret: str) -> Optional[str]:
    """Obtain a Spotify client-credentials access token."""
    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(
                SPOTIFY_AUTH_URL,
                data={"grant_type": "client_credentials"},
                auth=(client_id, client_secret),
            )
            resp.raise_for_status()
            return resp.json().get("access_token")
    except Exception as exc:
        logger.warning("Failed to obtain Spotify access token: %s", exc)
        return None


async def fetch_spotify_playlist_tracks(
    playlist_id: str, access_token: str, limit: int = 50
) -> List[Dict[str, Any]]:
    """Return simplified track dicts from a Spotify playlist."""
    url = f"{SPOTIFY_API_URL}/playlists/{playlist_id}/tracks"
    headers = {"Authorization": f"Bearer {access_token}"}
    params = {"limit": limit, "fields": "items(track(name,artists,album(name),popularity))"}

    try:
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(url, headers=headers, params=params)
            resp.raise_for_status()
    except Exception as exc:
        logger.warning("Spotify playlist %s fetch failed: %s", playlist_id, exc)
        return []

    items = resp.json().get("items", [])
    tracks = []
    for item in items:
        track = item.get("track")
        if not track:
            continue
        artists = ", ".join(a["name"] for a in track.get("artists", []))
        tracks.append(
            {
                "title": track.get("name", ""),
                "artist": artists,
                "album": track.get("album", {}).get("name", ""),
                "popularity": track.get("popularity", 0),
            }
        )
    return tracks


async def fetch_spotify_india_charts() -> Dict[str, Any]:
    """Fetch tracks from Spotify India chart playlists and the Instagram trending playlists."""
    if not settings.spotify_client_id or not settings.spotify_client_secret:
        logger.info("Spotify credentials not configured; skipping Spotify trending.")
        return {"source": "spotify", "tracks": [], "playlist_ids": []}

    token = await _get_spotify_access_token(
        settings.spotify_client_id, settings.spotify_client_secret
    )
    if not token:
        return {"source": "spotify", "tracks": [], "playlist_ids": []}

    all_tracks: List[Dict[str, Any]] = []
    for pid in settings.spotify_trending_playlist_ids:
        tracks = await fetch_spotify_playlist_tracks(pid, token)
        all_tracks.extend(tracks)
        logger.info("Fetched %d tracks from Spotify playlist %s", len(tracks), pid)

    # Deduplicate by (title, artist)
    seen = set()
    unique: List[Dict[str, Any]] = []
    for t in all_tracks:
        key = (t["title"].lower(), t["artist"].lower())
        if key not in seen:
            seen.add(key)
            unique.append(t)

    return {
        "source": "spotify",
        "tracks": unique,
        "playlist_ids": settings.spotify_trending_playlist_ids,
    }


# ── public API ────────────────────────────────────────────────────────────────

async def get_trending_tracks() -> Dict[str, Any]:
    """Aggregate trending track data from all available sources."""
    from app.services.listening_history import (
        get_lastfm_top_tracks_india,
        get_lastfm_top_artists_india,
    )

    results: Dict[str, Any] = {
        "sources": [],
        "tracks": [],
        "artists": [],
    }

    # ── Last.fm India charts ──────────────────────────────────────────────────
    if settings.lastfm_api_key:
        lastfm_tracks = await get_lastfm_top_tracks_india(settings.lastfm_api_key)
        lastfm_artists = await get_lastfm_top_artists_india(settings.lastfm_api_key)
        if lastfm_tracks:
            results["sources"].append("lastfm_india")
            results["tracks"].extend(lastfm_tracks[:30])
        if lastfm_artists:
            results["artists"].extend(lastfm_artists[:15])

    # ── Spotify Instagram-trending playlists ──────────────────────────────────
    spotify_data = await fetch_spotify_india_charts()
    if spotify_data["tracks"]:
        results["sources"].append("spotify_trending_playlists")
        spotify_strings = [
            f"{t['title']} – {t['artist']}" for t in spotify_data["tracks"]
        ]
        results["tracks"].extend(spotify_strings[:50])
        results["spotify_raw"] = spotify_data["tracks"]

    # Deduplicate track strings
    seen: set = set()
    deduped = []
    for t in results["tracks"]:
        if t.lower() not in seen:
            seen.add(t.lower())
            deduped.append(t)
    results["tracks"] = deduped

    return results
