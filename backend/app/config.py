"""All settings come from environment variables (or a local .env file), never from code.

That keeps secrets out of GitHub and lets the same code run on your laptop and in production.
"""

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

    @property
    def is_production(self) -> bool:
        return self.env == "production"

    @property
    def origins(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.allowed_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
