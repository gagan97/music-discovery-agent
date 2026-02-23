"""FastAPI application entry point."""

import logging

from fastapi import FastAPI

from app.routers import discovery, next_tracks

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s – %(message)s",
)

app = FastAPI(
    title="Music Discovery Agent",
    description=(
        "A personalised music discovery backend that combines your listening "
        "history with trending charts and an AI model to generate Spotify-style "
        "discovery playlists and contextual next-track suggestions."
    ),
    version="1.0.0",
)

app.include_router(discovery.router)
app.include_router(next_tracks.router)


@app.get("/health", tags=["health"])
async def health() -> dict:
    """Simple liveness probe."""
    return {"status": "ok"}
