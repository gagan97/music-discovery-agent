"""Tests for the Music Discovery Agent API.

These tests mock external services (LLM, ListenBrainz, Last.fm, Spotify, ChromaDB)
so no real API keys or network access are required.
"""

import json
from datetime import datetime, timezone
from typing import Any, Dict
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

# ── helpers ───────────────────────────────────────────────────────────────────

SAMPLE_PLAYLIST = [
    {
        "position": i,
        "title": f"Track {i}",
        "artist": f"Artist {i}",
        "album": f"Album {i}",
        "year": "2024",
        "genre": "Pop",
        "tags": ["pop", "indie"],
        "reason": "Great vibe",
        "search_query": f"Track {i} Artist {i}",
    }
    for i in range(1, 51)
]

SAMPLE_SUGGESTIONS = [
    {
        "position": i,
        "title": f"Next {i}",
        "artist": f"Artist {i}",
        "album": f"Album {i}",
        "year": "2024",
        "genre": "Rock",
        "tags": ["rock"],
        "reason": "Similar tempo",
        "search_query": f"Next {i} Artist {i}",
    }
    for i in range(1, 11)
]

SAMPLE_HISTORY: Dict[str, Any] = {
    "source": "listenbrainz",
    "artists": ["Artist A", "Artist B"],
    "tracks": ["Song X – Artist A", "Song Y – Artist B"],
    "raw": [],
}

SAMPLE_TRENDING: Dict[str, Any] = {
    "sources": ["lastfm_india"],
    "tracks": ["Hit 1 – Star 1", "Hit 2 – Star 2"],
    "artists": ["Star 1", "Star 2"],
}


# ── fixtures ──────────────────────────────────────────────────────────────────

@pytest.fixture(autouse=True)
def _mock_rag(monkeypatch):
    """Disable ChromaDB for all tests."""
    monkeypatch.setattr("app.services.rag_service.upsert_listening_history", lambda *a, **kw: None)
    monkeypatch.setattr("app.services.rag_service.upsert_trending_tracks", lambda *a, **kw: None)
    monkeypatch.setattr("app.services.rag_service.query_similar_history", lambda *a, **kw: [])
    monkeypatch.setattr("app.services.rag_service.query_similar_trending", lambda *a, **kw: [])


@pytest.fixture()
def mock_llm_discovery(monkeypatch):
    """Patch the LLM to return a valid discovery playlist JSON."""
    provider = MagicMock()
    provider.generate = AsyncMock(
        return_value=json.dumps({"playlist": SAMPLE_PLAYLIST})
    )
    monkeypatch.setattr("app.services.discovery_service.get_llm_provider", lambda: provider)
    return provider


@pytest.fixture()
def mock_llm_next_tracks(monkeypatch):
    """Patch the LLM to return valid next-tracks suggestions JSON."""
    provider = MagicMock()
    provider.generate = AsyncMock(
        return_value=json.dumps({"suggestions": SAMPLE_SUGGESTIONS})
    )
    monkeypatch.setattr("app.services.discovery_service.get_llm_provider", lambda: provider)
    return provider


@pytest.fixture()
def mock_external_services(monkeypatch):
    """Mock ListenBrainz, Last.fm and Spotify network calls."""
    monkeypatch.setattr(
        "app.services.listening_history.get_listening_history",
        AsyncMock(return_value=SAMPLE_HISTORY),
    )
    monkeypatch.setattr(
        "app.services.trending.get_trending_tracks",
        AsyncMock(return_value=SAMPLE_TRENDING),
    )


@pytest.fixture()
def client(mock_llm_discovery, mock_external_services):
    """TestClient with all external calls mocked for discovery tests."""
    # Clear module-level cache before each test
    import app.routers.discovery as disc_router
    disc_router._cache.clear()
    disc_router._running.clear()

    from app.main import app
    return TestClient(app)


# ── health ────────────────────────────────────────────────────────────────────

def test_health(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


# ── /discovery ────────────────────────────────────────────────────────────────

def test_discovery_returns_50_tracks(client):
    resp = client.get("/discovery")
    assert resp.status_code == 200
    data = resp.json()
    assert "playlist" in data
    assert len(data["playlist"]) == 50


def test_discovery_track_schema(client):
    resp = client.get("/discovery")
    track = resp.json()["playlist"][0]
    for field in ("position", "title", "artist", "search_query"):
        assert field in track, f"Missing field: {field}"


def test_discovery_includes_history_summary(client):
    resp = client.get("/discovery")
    data = resp.json()
    assert "listening_history_summary" in data
    assert data["listening_history_summary"]["source"] == "listenbrainz"


def test_discovery_includes_trending_context(client):
    resp = client.get("/discovery")
    data = resp.json()
    assert "trending_context" in data
    assert "lastfm_india" in data["trending_context"]["sources"]


def test_discovery_cached_result(client):
    """Second call returns cached result without re-running the pipeline."""
    resp1 = client.get("/discovery")
    resp2 = client.get("/discovery")
    assert resp1.status_code == 200
    assert resp2.status_code == 200
    # generated_at timestamps should be identical (same cached object)
    assert resp1.json()["generated_at"] == resp2.json()["generated_at"]


def test_discovery_fresh_flag(mock_llm_discovery, mock_external_services):
    """?fresh=true forces a new run each time."""
    import app.routers.discovery as disc_router
    disc_router._cache.clear()

    from app.main import app
    c = TestClient(app)

    resp1 = c.get("/discovery?fresh=true")
    resp2 = c.get("/discovery?fresh=true")
    assert resp1.status_code == 200
    assert resp2.status_code == 200
    # Both should succeed; provider should have been called twice
    assert mock_llm_discovery.generate.call_count == 2


# ── /trigger-discovery ────────────────────────────────────────────────────────

def test_trigger_discovery(mock_llm_discovery, mock_external_services):
    import app.routers.discovery as disc_router
    disc_router._cache.clear()
    disc_router._running.clear()

    from app.main import app
    c = TestClient(app)

    resp = c.post("/trigger-discovery")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] in ("triggered", "already_running")


# ── /next-tracks ──────────────────────────────────────────────────────────────

@pytest.fixture()
def next_client(mock_llm_next_tracks, mock_external_services, monkeypatch):
    monkeypatch.setattr(
        "app.services.listening_history.get_lastfm_similar_tracks",
        AsyncMock(return_value=[]),
    )
    from app.main import app
    return TestClient(app)


def test_next_tracks_returns_10(next_client):
    payload = {"title": "Bohemian Rhapsody", "artist": "Queen"}
    resp = next_client.post("/next-tracks", json=payload)
    assert resp.status_code == 200
    data = resp.json()
    assert "suggestions" in data
    assert len(data["suggestions"]) == 10


def test_next_tracks_echoes_current(next_client):
    payload = {"title": "Shape of You", "artist": "Ed Sheeran", "album": "÷"}
    resp = next_client.post("/next-tracks", json=payload)
    assert resp.status_code == 200
    ct = resp.json()["current_track"]
    assert ct["title"] == "Shape of You"
    assert ct["artist"] == "Ed Sheeran"
    assert ct["album"] == "÷"


def test_next_tracks_suggestion_schema(next_client):
    payload = {"title": "Hotel California", "artist": "Eagles"}
    resp = next_client.post("/next-tracks", json=payload)
    suggestion = resp.json()["suggestions"][0]
    for field in ("position", "title", "artist", "search_query"):
        assert field in suggestion, f"Missing field: {field}"


def test_next_tracks_missing_required_fields(next_client):
    # Missing 'artist' field
    resp = next_client.post("/next-tracks", json={"title": "Only Title"})
    assert resp.status_code == 422


# ── LLM provider factory ──────────────────────────────────────────────────────

def test_llm_factory_invalid_provider(monkeypatch):
    """An unknown provider should raise ValueError before any API call."""
    import importlib

    import app.config as cfg_mod

    monkeypatch.setattr(cfg_mod.settings, "llm_provider", "unknown_provider")

    import app.services.llm.factory as factory_mod
    factory_mod.get_llm_provider.cache_clear()

    with pytest.raises((ValueError, Exception)):
        factory_mod.get_llm_provider()

    factory_mod.get_llm_provider.cache_clear()


def test_llm_factory_openai_no_key(monkeypatch):
    import app.config as cfg_mod
    import app.services.llm.factory as factory_mod

    monkeypatch.setattr(cfg_mod.settings, "llm_provider", "openai")
    monkeypatch.setattr(cfg_mod.settings, "openai_api_key", None)
    factory_mod.get_llm_provider.cache_clear()

    with pytest.raises(ValueError, match="OPENAI_API_KEY"):
        factory_mod.get_llm_provider()

    factory_mod.get_llm_provider.cache_clear()


# ── Prompt / JSON parsing ─────────────────────────────────────────────────────

def test_extract_json_strips_markdown():
    from app.services.discovery_service import _extract_json

    raw = '```json\n{"playlist": []}\n```'
    result = _extract_json(raw)
    assert result == {"playlist": []}


def test_extract_json_no_fences():
    from app.services.discovery_service import _extract_json

    raw = '{"suggestions": [{"position": 1}]}'
    result = _extract_json(raw)
    assert result["suggestions"][0]["position"] == 1


def test_extract_json_raises_on_invalid():
    from app.services.discovery_service import _extract_json

    with pytest.raises((ValueError, Exception)):
        _extract_json("no json here at all")


def test_parse_tracks_builds_search_query():
    from app.services.discovery_service import _parse_tracks

    raw = [{"position": 1, "title": "Imagine", "artist": "John Lennon"}]
    tracks = _parse_tracks(raw, 10)
    assert tracks[0].search_query == "Imagine John Lennon"


def test_parse_tracks_uses_provided_search_query():
    from app.services.discovery_service import _parse_tracks

    raw = [
        {
            "position": 1,
            "title": "T",
            "artist": "A",
            "search_query": "custom search",
        }
    ]
    tracks = _parse_tracks(raw, 10)
    assert tracks[0].search_query == "custom search"
