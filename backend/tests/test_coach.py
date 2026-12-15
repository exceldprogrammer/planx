import json
from datetime import date, timedelta
from types import SimpleNamespace

import pytest

import app.coach as coach
import app.goals as goals_mod
import app.today as today_mod
from app.ai.base import DailyTask, Phase, PlanDraft, PlanRequest
from app.ai.gemini import GeminiProvider
from app.ai.offline import OfflineProvider

PW = "correct horse battery"


def signup(client, email="ada@example.com"):
    r = client.post("/api/auth/signup", json={"name": "Ada", "email": email, "password": PW, "timezone": "Africa/Lagos"})
    assert r.status_code == 201
    return r.json()


def add_goal(client, days=7, minutes=30):
    body = {"goal": "Read 24 books", "days_per_week": days, "minutes_per_day": minutes}
    d = client.post("/api/goals/draft", json=body)
    assert d.status_code == 200, d.text
    s = client.post("/api/goals", json={**body, "plan": d.json()["plan"], "provider": d.json()["provider"]})
    assert s.status_code == 201
    return s.json()["id"]


@pytest.fixture()
def clock(monkeypatch):
    """Lets a test pretend it's a different day."""
    state = {"today": date(2026, 12, 14)}  # a Monday

    def fake_today(_user):
        return state["today"]

    for mod in (coach, goals_mod, today_mod):
        monkeypatch.setattr(mod, "user_today", fake_today)
    return state


def test_offline_draft_has_four_phases(client):
    signup(client)
    r = client.post("/api/goals/draft", json={"goal": "Run a half marathon", "days_per_week": 4, "minutes_per_day": 45})
    assert r.status_code == 200
    plan = r.json()["plan"]
    assert r.json()["provider"] == "offline"
    assert len(plan["phases"]) == 4
    assert r.json()["end_date"].endswith("-12-31")


def test_free_user_limited_to_one_goal(client, clock):
    signup(client)
    add_goal(client)
    r = client.post("/api/goals/draft", json={"goal": "Learn French", "days_per_week": 3, "minutes_per_day": 20})
    assert r.status_code == 402


def test_ticking_all_tasks_starts_streak(client, clock):
    signup(client)
    add_goal(client)
    today = client.get("/api/today").json()
    assert today["tasks"] and today["streak"]["current"] == 0
    for t in today["tasks"]:
        today = client.post(f"/api/today/tasks/{t['id']}/toggle").json()
    assert today["streak"] == {**today["streak"], "current": 1, "today_complete": True}
    # unticking one task takes the day back off the streak
    today = client.post(f"/api/today/tasks/{today['tasks'][0]['id']}/toggle").json()
    assert today["streak"]["current"] == 0


def test_streak_builds_over_days_and_restore_works(client, clock):
    signup(client)
    add_goal(client)

    def finish_day():
        for t in client.get("/api/today").json()["tasks"]:
            client.post(f"/api/today/tasks/{t['id']}/toggle")

    for _ in range(3):  # Mon, Tue, Wed done
        finish_day()
        clock["today"] += timedelta(days=1)
    clock["today"] += timedelta(days=1)  # Thursday missed, now Friday
    s = client.get("/api/today").json()["streak"]
    assert s["current"] == 0 and s["can_restore"] and s["streak_if_restored"] == 4
    assert s["missed_day"] == "2026-12-17"

    r = client.post("/api/streak/restore")
    assert r.status_code == 200
    s = r.json()["streak"]
    assert s["current"] == 4 and s["restores_left"] == 0
    finish_day()
    assert client.get("/api/today").json()["streak"]["current"] == 5

    # the free restore is used up for December
    clock["today"] += timedelta(days=2)  # skip Saturday
    assert client.post("/api/streak/restore").status_code == 402

    # a bought restore pack saves it, and is used up
    from app.db import SessionLocal
    from app.models import User

    with SessionLocal() as db:
        db.query(User).one().extra_restores = 1
        db.commit()
    r = client.post("/api/streak/restore")
    assert r.status_code == 200 and r.json()["streak"]["extra_restores"] == 0


def test_no_restore_without_a_streak_to_save(client, clock):
    signup(client)
    add_goal(client)
    clock["today"] += timedelta(days=2)
    s = client.get("/api/today").json()["streak"]
    assert not s["can_restore"]
    assert client.post("/api/streak/restore").status_code == 409


def test_rest_days_do_not_break_streak(client, clock):
    signup(client)
    add_goal(client, days=3)  # offline planner uses mon, wed, fri
    for _ in range(3):  # Mon, Tue (rest day), Wed
        for t in client.get("/api/today").json()["tasks"]:
            client.post(f"/api/today/tasks/{t['id']}/toggle")
        clock["today"] += timedelta(days=1)
    assert client.get("/api/today").json()["streak"]["current"] == 2  # Thursday is a rest day: still 2


def test_cannot_tick_someone_elses_task(client, clock):
    signup(client)
    add_goal(client)
    task_id = client.get("/api/today").json()["tasks"][0]["id"]
    client.post("/api/auth/logout")
    signup(client, "eve@example.com")
    assert client.post(f"/api/today/tasks/{task_id}/toggle").status_code == 404


def test_cannot_archive_someone_elses_goal(client, clock):
    signup(client)
    goal_id = add_goal(client)
    client.post("/api/auth/logout")
    signup(client, "eve@example.com")
    assert client.delete(f"/api/goals/{goal_id}").status_code == 404


def test_ai_draft_cap(client, monkeypatch):
    from app.config import get_settings

    monkeypatch.setattr(get_settings(), "free_ai_drafts_per_day", 2)
    signup(client)
    body = {"goal": "Learn French", "days_per_week": 3, "minutes_per_day": 20}
    codes = [client.post("/api/goals/draft", json=body).status_code for _ in range(3)]
    assert codes == [200, 200, 429]


def test_cleaned_clamps_bad_ai_output():
    bad = PlanDraft(
        title="  Run  ", why="x", success_metric="y", first_week_tip="z",
        phases=[Phase(name="Base", focus="f", milestone="m", daily_tasks=[
            DailyTask(title="Run", minutes=900, days=["Monday", "funday", "WED"], time_of_day="25:99"),
        ])] * 6,
    )
    c = bad.cleaned()
    assert len(c.phases) == 4
    t = c.phases[0].daily_tasks[0]
    assert t.minutes == 240 and t.days == ["mon", "wed"] and t.time_of_day == "07:00" and c.title == "Run"


def test_gemini_provider_parses_json(monkeypatch):
    plan = OfflineProvider().draft_plan(PlanRequest("Read more", 3, 20, date(2026, 12, 14), date(2027, 12, 31)))
    provider = GeminiProvider(api_key="test-key", model="gemini-test")
    calls = {}

    def fake_generate(**kwargs):
        calls.update(kwargs)
        return SimpleNamespace(text=json.dumps(plan.model_dump()))

    monkeypatch.setattr(provider.client.models, "generate_content", fake_generate)
    out = provider.draft_plan(PlanRequest("Read more", 3, 20, date(2026, 12, 14), date(2027, 12, 31)))
    assert out.title == plan.title
    assert calls["model"] == "gemini-test"
    assert calls["config"].response_mime_type == "application/json"


def test_split_phases_covers_range():
    parts = coach.split_phases(date(2026, 12, 14), date(2027, 12, 31), 4)
    assert parts[0][0] == date(2026, 12, 14) and parts[-1][1] == date(2027, 12, 31)
    for (_, e), (s, _) in zip(parts, parts[1:]):
        assert s == e + timedelta(days=1)
