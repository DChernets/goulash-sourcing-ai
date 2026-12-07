"""Application settings loaded from environment variables and .env."""

from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parent.parent


class Settings(BaseSettings):
    """Runtime configuration for the supplier sourcing backend."""

    model_config = SettingsConfigDict(
        env_file=str(PROJECT_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    gemini_api_key: str = ""
    dadata_api_key: str = ""

    gemini_discovery_model: str = "gemini-3.5-flash-lite"
    gemini_extract_model: str = "gemini-3.5-flash-lite"
    gemini_decision_model: str = "gemini-3.8-flash"

    database_path: str = "./data/goulash.db"
    stale_after_days: int = 7
    max_crawl_sites: int = 8
    max_subpages_per_site: int = 4

    frontend_dist_dir: str = str(PROJECT_ROOT / "frontend" / "dist")
    host: str = "127.0.0.1"
    port: int = 8096

    def resolved_db_path(self) -> Path:
        """Resolve database path relative to project root when needed."""
        path = Path(self.database_path)
        if not path.is_absolute():
            return PROJECT_ROOT / path
        return path
