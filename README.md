# Music Discovery Agent

A personalised music discovery backend built with **FastAPI** and Python.
It combines your listening history (ListenBrainz / Last.fm) with currently trending charts (Last.fm India, Spotify) and an AI model to produce Spotify-style discovery playlists and contextual next-track suggestions – all exposed as JSON API endpoints for use with home-lab setups like Navidrome or Plex.

---

## Features

| Feature | Detail |
|---|---|
| 🎵 **Discovery playlist** | 50 personalised tracks inspired by your listening habits and Indian charts |
| ⚡ **Pre-processing** | Trigger background discovery; `/discovery` returns cached result instantly |
| ▶️ **Next tracks** | Suggest 10 tracks to play after the currently playing song |
| 🤖 **LLM plug-and-play** | Swap between OpenAI, Google Gemini and DeepSeek with one env-var change |
| 📚 **RAG enrichment** | ChromaDB vector store persists history & trending data for smarter prompts |
| 🇮🇳 **India trending** | Last.fm India charts + Spotify Instagram-trending playlists |
| 📦 **JSON responses** | Full track metadata (title, artist, album, year, genre, tags, search query) |

---

## Quick Start

### 1. Clone and install

```bash
git clone https://github.com/gagan97/music-discovery-agent.git
cd music-discovery-agent
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
```

### 2. Configure

```bash
cp .env.example .env
# Edit .env – set at minimum:
#   LLM_PROVIDER + the matching API key
#   LISTENBRAINZ_USERNAME  or  LASTFM_USERNAME + LASTFM_API_KEY
#   SPOTIFY_CLIENT_ID + SPOTIFY_CLIENT_SECRET  (for Instagram trending playlists)
```

### 3. Run

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

OpenAPI docs are available at `http://localhost:8000/docs`.

---

## API Reference

### `GET /health`
Liveness probe.

```json
{"status": "ok"}
```

---

### `POST /trigger-discovery`
Kick off a background discovery pipeline.  
The result will be cached and returned by the next call to `GET /discovery`.

**Query params**
| Param | Type | Default | Description |
|---|---|---|---|
| `user` | string | *from config* | Override the configured username |

**Response**
```json
{"status": "triggered", "message": "Discovery pipeline started for user '...'"}
```

---

### `GET /discovery`
Return a 50-track personalised discovery playlist.

**Query params**
| Param | Type | Default | Description |
|---|---|---|---|
| `user` | string | *from config* | Override the configured username |
| `fresh` | bool | `false` | Force a synchronous re-run even if a cached result exists |

**Response (abbreviated)**
```json
{
  "user": "my_username",
  "generated_at": "2024-01-01T12:00:00Z",
  "listening_history_summary": {
    "source": "listenbrainz",
    "top_artists": ["Arijit Singh", "Coldplay"],
    "top_tracks": ["Tum Hi Ho – Arijit Singh"],
    "total_listens_fetched": 100
  },
  "trending_context": {
    "sources": ["lastfm_india", "spotify_trending_playlists"],
    "sample_trending_tracks": ["Kesariya – Arijit Singh"]
  },
  "playlist": [
    {
      "position": 1,
      "title": "Tum Hi Ho",
      "artist": "Arijit Singh",
      "album": "Aashiqui 2",
      "year": "2013",
      "genre": "Bollywood",
      "tags": ["romantic", "hindi"],
      "reason": "Matches your top-played artist and romantic mood profile",
      "search_query": "Tum Hi Ho Arijit Singh"
    }
  ]
}
```

---

### `POST /next-tracks`
Suggest the next 10 tracks to play after the currently playing song.

**Request body**
```json
{
  "title": "Bohemian Rhapsody",
  "artist": "Queen",
  "album": "A Night at the Opera",
  "genre": "Rock",
  "tags": ["classic rock", "epic"]
}
```

**Response (abbreviated)**
```json
{
  "current_track": {"title": "Bohemian Rhapsody", "artist": "Queen", ...},
  "suggestions": [
    {
      "position": 1,
      "title": "Hotel California",
      "artist": "Eagles",
      "search_query": "Hotel California Eagles",
      ...
    }
  ]
}
```

---

## Configuration Reference

All configuration is via environment variables (or a `.env` file).

| Variable | Default | Description |
|---|---|---|
| `LLM_PROVIDER` | `openai` | `openai` \| `gemini` \| `deepseek` |
| `OPENAI_API_KEY` | – | OpenAI API key |
| `OPENAI_MODEL` | `gpt-4o-mini` | OpenAI model name |
| `GEMINI_API_KEY` | – | Google Gemini API key |
| `GEMINI_MODEL` | `gemini-1.5-flash` | Gemini model name |
| `DEEPSEEK_API_KEY` | – | DeepSeek API key |
| `DEEPSEEK_MODEL` | `deepseek-chat` | DeepSeek model name |
| `DEEPSEEK_BASE_URL` | `https://api.deepseek.com` | DeepSeek API base URL |
| `LISTENBRAINZ_USERNAME` | – | ListenBrainz username (no key needed) |
| `LASTFM_API_KEY` | – | Last.fm API key |
| `LASTFM_USERNAME` | – | Last.fm username |
| `SPOTIFY_CLIENT_ID` | – | Spotify app client ID |
| `SPOTIFY_CLIENT_SECRET` | – | Spotify app client secret |
| `RAG_ENABLED` | `true` | Enable/disable ChromaDB RAG enrichment |
| `CHROMA_PERSIST_DIRECTORY` | `./chroma_db` | Directory for ChromaDB persistence |
| `DISCOVERY_CACHE_TTL_SECONDS` | `3600` | Cache TTL for discovery results |

---

## Architecture

```
app/
├── main.py                    # FastAPI app + router registration
├── config.py                  # Pydantic-Settings configuration
├── models/
│   └── schemas.py             # Request / response Pydantic models
├── routers/
│   ├── discovery.py           # GET /discovery, POST /trigger-discovery
│   └── next_tracks.py         # POST /next-tracks
└── services/
    ├── listening_history.py   # ListenBrainz + Last.fm history & similar tracks
    ├── trending.py            # Spotify playlist + Last.fm India chart fetching
    ├── rag_service.py         # ChromaDB vector store (upsert + query)
    ├── discovery_service.py   # Prompt building, LLM orchestration, JSON parsing
    └── llm/
        ├── base.py            # Abstract BaseLLMProvider
        ├── factory.py         # Provider factory (reads LLM_PROVIDER env-var)
        ├── openai_provider.py
        ├── gemini_provider.py
        └── deepseek_provider.py
```

### RAG Design

- **What is stored**: listening history tracks and trending tracks as text documents.
- **When it runs**: on every `/discovery` call, history and trending data are upserted into ChromaDB, then queried with the user's top artists as a seed.
- **Why**: semantically similar tracks surface hidden patterns across long history, improving recommendation diversity beyond what fits in a single prompt.

---

## Running Tests

```bash
pip install -r requirements-dev.txt
pytest
```
