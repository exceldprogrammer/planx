import pytest

import app.reminders as reminders
from app.db import SessionLocal
from app.models import AuthSession, Goal, PasswordReset, TaskTemplate, User

PW = "correct horse battery"


@pytest.fixture()
def outbox(monkeypatch):
    sent = []
    monkeypatch.setattr(reminders, "send_email", lambda to, subject, text, link=None: sent.append((to, link)) or True)
    return sent


def test_forgot_and_reset_password(client, outbox):
    client.post("/api/auth/signup", json={"name": "Ada", "email": "ada@example.com", "password": PW})
    client.post("/api/auth/logout")
    assert client.post("/api/auth/forgot", json={"email": "nobody@example.com"}).status_code == 202
    assert client.post("/api/auth/forgot", json={"email": "ADA@example.com"}).status_code == 202
    assert len(outbox) == 1  # only real accounts get an email, but the answer is the same
    token = outbox[0][1].split("token=")[1]
    with SessionLocal() as db:
        assert db.query(PasswordReset).one().token_hash != token  # only a hash is stored
    r = client.post("/api/auth/reset", json={"token": token, "password": "a brand new password"})
    assert r.status_code == 200
    assert client.post("/api/auth/reset", json={"token": token, "password": "another password!!"}).status_code == 400
    client.post("/api/auth/logout")
    assert client.post("/api/auth/login", json={"email": "ada@example.com", "password": PW}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "ada@example.com", "password": "a brand new password"}).status_code == 200


def test_reset_logs_out_other_devices(client, outbox):
    client.post("/api/auth/signup", json={"name": "Ada", "email": "ada@example.com", "password": PW})
    old = client.cookies.get("planx_session")
    client.post("/api/auth/forgot", json={"email": "ada@example.com"})
    client.post("/api/auth/reset", json={"token": outbox[0][1].split("token=")[1], "password": "a brand new password"})
    client.cookies.clear()
    client.cookies.set("planx_session", old)
    assert client.get("/api/auth/me").status_code == 401


def test_delete_account_removes_everything(client):
    client.post("/api/auth/signup", json={"name": "Ada", "email": "ada@example.com", "password": PW})
    body = {"goal": "Read 24 books", "days_per_week": 7, "minutes_per_day": 30}
    d = client.post("/api/goals/draft", json=body).json()
    client.post("/api/goals", json={**body, "plan": d["plan"], "provider": d["provider"]})
    assert client.post("/api/auth/delete-account", json={"confirm": "yes"}).status_code == 422
    assert client.post("/api/auth/delete-account", json={"confirm": "DELETE"}).status_code == 204
    assert client.get("/api/auth/me").status_code == 401
    with SessionLocal() as db:
        assert db.query(User).count() == db.query(Goal).count() == db.query(TaskTemplate).count() == db.query(AuthSession).count() == 0


def test_vapid_keys_created_once_and_reused(monkeypatch):
    from app.config import get_settings
    from app.keys import ensure_vapid_keys

    s = get_settings()
    monkeypatch.setattr(s, "auto_vapid", True)
    monkeypatch.setattr(s, "vapid_public_key", "")
    monkeypatch.setattr(s, "vapid_private_key", "")
    from app.db import Base, engine

    Base.metadata.create_all(engine)
    ensure_vapid_keys()
    first = s.vapid_public_key
    assert first and s.push_enabled
    monkeypatch.setattr(s, "vapid_public_key", "")
    monkeypatch.setattr(s, "vapid_private_key", "")
    ensure_vapid_keys()
    assert s.vapid_public_key == first  # same keys after a restart
