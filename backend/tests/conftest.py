import os

# Tests use SQLite unless PLANX_TEST_DATABASE_URL points at a Postgres test database.
os.environ["PLANX_DATABASE_URL"] = os.environ.get("PLANX_TEST_DATABASE_URL", "sqlite:///./test.db")
os.environ["PLANX_FRONTEND_DIST"] = "/nonexistent"
os.environ["PLANX_AUTO_VAPID"] = "false"
os.environ["PLANX_AI_PROVIDER"] = "offline"  # tests never call a real AI

import pytest
from fastapi.testclient import TestClient

from app.db import Base, engine
from app.main import app
from app.ratelimit import email_limiter, login_limiter, signup_limiter


@pytest.fixture()
def client():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    login_limiter.reset()
    signup_limiter.reset()
    email_limiter.reset()
    with TestClient(app, base_url="http://localhost:8000") as c:
        yield c
