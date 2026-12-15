"""All settings come from environment variables (or a local .env file), never from code.

That keeps secrets out of GitHub and lets the same code run on your laptop and in production.
"""

import os
from functools import lru_cache

from pydantic import field_validator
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

    # The address people use to open planx, e.g. https://planx.onrender.com (used for Google sign-in links).
    public_url: str = "http://localhost:5173"
    # A long random string used to encrypt Google tokens. Required in production: python -c "import secrets; print(secrets.token_urlsafe(48))"
    secret_key: str = "dev-only-secret-change-me"

    # ---- Google sign-in and Calendar (free: console.cloud.google.com) ----
    google_client_id: str = ""
    google_client_secret: str = ""

    # ---- Reminders ----
    # Web push keys. Leave empty and planx creates and stores its own on first start.
    auto_vapid: bool = True
    vapid_public_key: str = ""
    vapid_private_key: str = ""
    vapid_subject: str = "mailto:hello@planx.app"
    # Email via Resend (free: 3,000 emails a month)
    resend_api_key: str = ""
    email_from: str = "planx <reminders@planx.app>"
    # Shared secret the free scheduler sends when it asks planx to send reminders.
    cron_secret: str = ""

    # ---- Payments: Paystack (cards from Nigeria and abroad, bank transfer, USSD) ----
    paystack_secret_key: str = ""  # sk_test_... while testing, sk_live_... when live
    paystack_plan_monthly: str = ""  # plan codes (PLN_...) created in the Paystack dashboard
    paystack_plan_yearly: str = ""
    # Prices in kobo (₦1 = 100 kobo). They must match the plans in Paystack.
    price_monthly_kobo: int = 250_000  # ₦2,500
    price_yearly_kobo: int = 2_000_000  # ₦20,000
    price_restore_pack_kobo: int = 50_000  # ₦500
    restore_pack_size: int = 3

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
    def google_enabled(self) -> bool:
        return bool(self.google_client_id and self.google_client_secret)

    @field_validator("database_url")
    @classmethod
    def use_psycopg(cls, v: str) -> str:
        """Neon and Render give URLs like postgresql://... ; SQLAlchemy needs to know to use psycopg."""
        for prefix in ("postgres://", "postgresql://"):
            if v.startswith(prefix):
                return "postgresql+psycopg://" + v[len(prefix):]
        return v

    @property
    def payments_enabled(self) -> bool:
        return bool(self.paystack_secret_key and self.paystack_plan_monthly and self.paystack_plan_yearly)

    @property
    def push_enabled(self) -> bool:
        return bool(self.vapid_public_key and self.vapid_private_key)

    @property
    def origins(self) -> list[str]:
        extra = [o.strip().rstrip("/") for o in self.allowed_origins.split(",") if o.strip()]
        return [self.public_url.rstrip("/"), *extra]  # planx's own address is always allowed


@lru_cache
def get_settings() -> Settings:
    return Settings()
