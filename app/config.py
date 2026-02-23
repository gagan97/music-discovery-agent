"""Application configuration loaded from environment variables."""

from typing import List, Optional

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Central configuration for the music discovery agent."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # ── LLM ─────────────────────────────────────────────────────────────────
    llm_provider: str = "openai"  # openai | gemini | deepseek
    openai_api_key: Optional[str] = None
    openai_model: str = "gpt-4o-mini"
    gemini_api_key: Optional[str] = None
    gemini_model: str = "gemini-1.5-flash"
    deepseek_api_key: Optional[str] = None
    deepseek_model: str = "deepseek-chat"
    deepseek_base_url: str = "https://api.deepseek.com"

    # ── Music services ───────────────────────────────────────────────────────
    lastfm_api_key: Optional[str] = None
    lastfm_username: Optional[str] = None
    listenbrainz_username: Optional[str] = None

    # ── Spotify ──────────────────────────────────────────────────────────────
    spotify_client_id: Optional[str] = None
    spotify_client_secret: Optional[str] = None
    # Playlists: Instagram trending songs (India-focused)
    spotify_trending_playlist_ids: List[str] = [
        "0S9vIH9hPwfjrGhfKi06em",
        "6dSz0AWxkgBfhlNBFyzqFf",
    ]

    # ── RAG / vector store ───────────────────────────────────────────────────
    rag_enabled: bool = True
    chroma_persist_directory: str = "./chroma_db"

    # ── Discovery cache ──────────────────────────────────────────────────────
    # Maximum age of a cached discovery result before it is considered stale
    discovery_cache_ttl_seconds: int = 3600

    @field_validator("llm_provider")
    @classmethod
    def validate_llm_provider(cls, v: str) -> str:
        allowed = {"openai", "gemini", "deepseek"}
        if v not in allowed:
            raise ValueError(f"llm_provider must be one of {allowed}")
        return v


settings = Settings()
