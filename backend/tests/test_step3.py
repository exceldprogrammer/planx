from datetime import date, datetime, timedelta, timezone

import pytest

import app.coach as coach
import app.goals as goals_mod
import app.google as google
import app.reminders as reminders
import app.today as today_mod
from app.config import get_settings
from app.crypto import decrypt, encrypt
from app.db import SessionLocal
from app.models import Goal, GoalPhase, PushSubscription, TaskTemplate, User

PW = "correct horse battery"


@pytest.fixture()
def google_on(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "google_client_id", "cid")
    monkeypatch.setattr(s, "google_client_secret", "csecret")
    calls = {"synced": []}
    monkeypatch.setattr(google, "exchange_code", lambda code, verifier: {
        "access_token": "at", "refresh_token": "rt", "scope": f"openid email {google.CAL_SCOPE}"})
    monkeypatch.setattr(google, "fetch_userinfo", lambda token: {
        "sub": "g-123", "email": "Ada@Gmail.com", "email_verified": True, "given_name": "Ada"})
    monkeypatch.setattr(google, "sync_user_calendar", lambda uid: calls["synced"].append(uid))
    return calls


def start_flow(client, intent="login"):
    r = client.get(f"/api/auth/google/start?intent={intent}&tz=Africa/Lagos", follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"].startswith(google.AUTH_URL)
    from urllib.parse import parse_qs, urlparse

    q = parse_qs(urlparse(r.headers["location"]).query)
    assert q["code_challenge_method"] == ["S256"]
    return q["state"][0], q


def test_google_start_hidden_when_not_configured(client):
    assert client.get("/api/auth/google/start", follow_redirects=False).status_code == 404


def test_google_login_creates_user_and_session(client, google_on):
    state, q = start_flow(client)
    assert google.CAL_SCOPE not in q["scope"][0]  # plain sign-in asks for no calendar access
    r = client.get(f"/api/auth/google/callback?code=abc&state={state}", follow_redirects=False)
    assert r.status_code == 302 and r.headers["location"] == "/today"
    me = client.get("/api/auth/me").json()
    assert me["email"] == "ada@gmail.com" and me["timezone"] == "Africa/Lagos"


def test_google_state_mismatch_rejected(client, google_on):
    start_flow(client)
    r = client.get("/api/auth/google/callback?code=abc&state=forged", follow_redirects=False)
    assert r.headers["location"] == "/login?error=google"
    assert client.get("/api/auth/me").status_code == 401


def test_google_links_existing_password_account(client, google_on):
    client.post("/api/auth/signup", json={"name": "Ada", "email": "ada@gmail.com", "password": PW})
    client.post("/api/auth/logout")
    state, _ = start_flow(client)
    client.get(f"/api/auth/google/callback?code=abc&state={state}", follow_redirects=False)
    with SessionLocal() as db:
        assert db.query(User).count() == 1
        assert db.query(User).one().google_sub == "g-123"


def test_calendar_connect_stores_encrypted_token_and_syncs(client, google_on):
    client.post("/api/auth/signup", json={"name": "Ada", "email": "other@example.com", "password": PW})
    state, q = start_flow(client, "calendar")
    assert google.CAL_SCOPE in q["scope"][0] and q["access_type"] == ["offline"]
    r = client.get(f"/api/auth/google/callback?code=abc&state={state}", follow_redirects=False)
    assert r.headers["location"] == "/settings?calendar=connected"
    with SessionLocal() as db:
        u = db.query(User).one()
        assert u.google_refresh_token != "rt" and decrypt(u.google_refresh_token) == "rt"
    assert len(google_on["synced"]) == 1
    assert client.get("/api/settings").json()["calendar_connected"] is True
    assert client.delete("/api/calendar").status_code == 204
    assert client.get("/api/settings").json()["calendar_connected"] is False


def test_encrypt_roundtrip():
    token = encrypt("secret-refresh-token")
    assert "secret" not in token and decrypt(token) == "secret-refresh-token"
    assert decrypt("garbage") is None


def test_event_body_repeats_weekly_until_phase_end():
    goal = Goal(title="Read 24 books")
    phase = GoalPhase(name="Start", start_date=date.today(), end_date=date.today() + timedelta(days=60))
    t = TaskTemplate(title="Read 15 pages", minutes=20, days="mon,wed,fri", time_of_day="07:30")
    body = google.event_body(t, phase, goal, "Africa/Lagos")
    assert body["recurrence"][0].startswith("RRULE:FREQ=WEEKLY;BYDAY=MO,WE,FR;UNTIL=")
    start = datetime.fromisoformat(body["start"]["dateTime"])
    assert start.weekday() in (0, 2, 4) and start.hour == 7 and start.minute == 30
    assert datetime.fromisoformat(body["end"]["dateTime"]) - start == timedelta(minutes=20)


def test_settings_update_validates(client):
    client.post("/api/auth/signup", json={"name": "Ada", "email": "ada@example.com", "password": PW})
    assert client.patch("/api/settings", json={"reminder_morning": "25:00"}).status_code == 422
    assert client.patch("/api/settings", json={"timezone": "Mars/Base"}).status_code == 422
    r = client.patch("/api/settings", json={"reminder_morning": "06:30", "reminder_evening": "", "email_reminders": True})
    assert r.json()["reminder_morning"] == "06:30" and r.json()["reminder_evening"] == ""


def test_push_subscribe_requires_https(client):
    client.post("/api/auth/signup", json={"name": "Ada", "email": "ada@example.com", "password": PW})
    bad = {"endpoint": "http://evil.example/x", "keys": {"p256dh": "a", "auth": "b"}}
    assert client.post("/api/push/subscribe", json=bad).status_code == 422
    ok = {"endpoint": "https://push.example/abc", "keys": {"p256dh": "a", "auth": "b"}}
    assert client.post("/api/push/subscribe", json=ok).status_code == 201
    assert client.get("/api/settings").json()["push_devices"] is True


def test_cron_requires_secret(client, monkeypatch):
    assert client.post("/api/cron/reminders").status_code == 403  # no secret configured: always refused
    monkeypatch.setattr(get_settings(), "cron_secret", "s3cret")
    assert client.post("/api/cron/reminders", headers={"X-Cron-Secret": "wrong"}).status_code == 403
    assert client.post("/api/cron/reminders", headers={"X-Cron-Secret": "s3cret"}).status_code == 200


def test_reminders_sent_once_in_window(client, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "vapid_public_key", "pub")
    monkeypatch.setattr(s, "vapid_private_key", "priv")
    sent = []
    monkeypatch.setattr(reminders, "push_one", lambda sub, payload: sent.append(payload["title"]) or True)
    fixed = date(2026, 12, 14)
    for mod in (coach, goals_mod, today_mod):
        monkeypatch.setattr(mod, "user_today", lambda _u: fixed)

    client.post("/api/auth/signup", json={"name": "Ada", "email": "ada@example.com", "password": PW, "timezone": "Africa/Lagos"})
    body = {"goal": "Read 24 books", "days_per_week": 7, "minutes_per_day": 30}
    d = client.post("/api/goals/draft", json=body).json()
    client.post("/api/goals", json={**body, "plan": d["plan"], "provider": d["provider"]})
    client.post("/api/push/subscribe", json={"endpoint": "https://push.example/abc", "keys": {"p256dh": "a", "auth": "b"}})

    lagos_8am = datetime(2026, 12, 14, 7, 5, tzinfo=timezone.utc)  # 08:05 in Lagos
    with SessionLocal() as db:
        # make the goal start today in this fake timeline
        for g in db.query(Goal).all():
            g.start_date = fixed
            g.phases[0].start_date = fixed
        db.commit()
        assert reminders.run_reminders(db, lagos_8am)["morning"] == 1
        assert reminders.run_reminders(db, lagos_8am + timedelta(minutes=30))["morning"] == 0  # once a day
        assert reminders.run_reminders(db, lagos_8am.replace(hour=19, minute=10))["evening"] == 1
    assert sent == ["Good morning, Ada ☀️", "Keep your streak alive 🔥"]


def test_dead_push_subscription_removed(client, monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "vapid_public_key", "pub")
    monkeypatch.setattr(s, "vapid_private_key", "priv")
    monkeypatch.setattr(reminders, "push_one", lambda sub, payload: None)  # device unsubscribed
    client.post("/api/auth/signup", json={"name": "Ada", "email": "ada@example.com", "password": PW})
    client.post("/api/push/subscribe", json={"endpoint": "https://push.example/abc", "keys": {"p256dh": "a", "auth": "b"}})
    assert client.post("/api/push/test").status_code == 409
    with SessionLocal() as db:
        assert db.query(PushSubscription).count() == 0
