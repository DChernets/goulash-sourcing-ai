"""Application settings loaded from environment variables and .env."""

from __future__ import annotations

from pathlib import Path

from google import genai
from google.genai import types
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
    gemini_proxy_url: str = ""
    dadata_api_key: str = ""
    sensor_readonly_database_url: str = ""
    twogis_api_key: str = ""

    gemini_discovery_model: str = "gemini-3.5-flash-lite"
    gemini_extract_model: str = "gemini-3.5-flash-lite"
    gemini_decision_model: str = "gemini-3.5-flash"

    database_path: str = "./data/goulash.db"
    stale_after_days: int = 7
    max_crawl_sites: int = 8
    max_maps_places: int = 8
    max_b2b_sites: int = 5
    max_subpages_per_site: int = 4
    max_sensor_offers: int = 5

    session_days: int = 30
    cookie_secure: bool = False
    admin_username: str = "admin"
    admin_password: str = ""
    demo_username: str = "demo"

    frontend_dist_dir: str = str(PROJECT_ROOT / "frontend" / "dist")
    host: str = "127.0.0.1"
    port: int = 8096

    def resolved_db_path(self) -> Path:
        """Resolve database path relative to project root when needed."""
        path = Path(self.database_path)
        if not path.is_absolute():
            return PROJECT_ROOT / path
        return path


def build_genai_client(cfg: Settings) -> genai.Client:
    """Create a Gemini client, routing ONLY Gemini traffic through optional proxy."""
    api_key = cfg.gemini_api_key or "dummy-for-tests"
    proxy = cfg.gemini_proxy_url.strip()
    if proxy:
        return genai.Client(
            api_key=api_key,
            http_options=types.HttpOptions(
                client_args={"proxy": proxy},
                async_client_args={"proxy": proxy},
            ),
        )
    return genai.Client(api_key=api_key)
