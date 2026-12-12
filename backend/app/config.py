"""All settings come from environment variables (or a local .env file), never from code.

That keeps secrets out of GitHub and lets the same code run on your laptop and in production.
"""

import os
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_prefix="PLANX_", extra="ignore")

    env: str = "development"  # "production" turns on the strict settings below
    # SQLite needs no setup for local development. Production uses a free Postgres (Neon/Supabase):
    # postgresql+psycopg://user:pass@host/db
    database_url: str = "sqlite:///./planx.db"

    session_days: int = 30
    cookie_name: str = "planx_session"
    # Comma-separated list of sites allowed to call the API from a browser.
    allowed_origins: str = "http://localhost:5173,http://localhost:8000"

    # Folder with the built React app (frontend/dist). FastAPI serves it so the app and API share one
    # address: one free server, and login cookies stay first-party (no cross-site cookie problems).
    frontend_dist: str = "../frontend/dist"

    # ---- AI planner ----
    # "auto" uses Gemini if its key is set, then Claude, otherwise the free offline planner.
    ai_provider: str = "auto"  # auto | gemini | claude | offline
    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.8-flash"
    anthropic_api_key: str = ""
    claude_model: str = "claude-opus-5-5"

    # ---- Plans and limits (change these to tune the business model) ----
    free_goal_limit: int = 1
    pro_goal_limit: int = 20
    free_restores_per_month: int = 1
    pro_restores_per_month: int = 5
    free_ai_drafts_per_day: int = 5  # protects the free AI quota from being drained by one user
    pro_ai_drafts_per_day: int = 30

    @property
    def gemini_key(self) -> str:
        return self.gemini_api_key or os.environ.get("GEMINI_API_KEY", "")

    @property
    def anthropic_key(self) -> str:
        return self.anthropic_api_key or os.environ.get("ANTHROPIC_API_KEY", "")

    @property
    def is_production(self) -> bool:
        return self.env == "production"

    @property
    def origins(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.allowed_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
