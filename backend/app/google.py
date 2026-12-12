"""Google sign-in and Google Calendar.

Sign-in uses the standard OAuth "authorization code" flow with PKCE: planx sends the visitor to Google,
Google sends them back with a one-time code, and planx swaps the code for the person's verified email.
For Calendar we ask for the narrow `calendar.app.created` permission: planx can only see and change the
"planx" calendar it creates, never the rest of someone's calendar.
"""

from __future__ import annotations

import base64
import hashlib
import logging
import secrets
from datetime import date, datetime, timedelta
from urllib.parse import urlencode
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import requests
from fastapi import APIRouter, BackgroundTasks, HTTPException, Request
from fastapi.responses import RedirectResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from .ai.base import WEEKDAYS
from .auth import DB, CurrentUser, _start_session, current_user
from .config import get_settings
from .crypto import decrypt, encrypt
from .db import SessionLocal
from .models import Goal, GoalPhase, TaskTemplate, User

log = logging.getLogger("planx.google")
router = APIRouter(prefix="/api", tags=["google"])

AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
CAL_API = "https://www.googleapis.com/calendar/v3"
CAL_SCOPE = "https://www.googleapis.com/auth/calendar.app.created"
FLOW_COOKIE = "planx_oauth"
TIMEOUT = 15


class GoogleError(RuntimeError):
    pass


def redirect_uri() -> str:
    return f"{get_settings().public_url.rstrip('/')}/api/auth/google/callback"


# ---------------- HTTP calls to Google (kept small so tests can replace them) ----------------


def exchange_code(code: str, verifier: str) -> dict:
    s = get_settings()
    r = requests.post(TOKEN_URL, timeout=TIMEOUT, data={
        "code": code, "client_id": s.google_client_id, "client_secret": s.google_client_secret,
        "redirect_uri": redirect_uri(), "grant_type": "authorization_code", "code_verifier": verifier,
    })
    if r.status_code != 200:
        raise GoogleError(f"token exchange failed ({r.status_code})")
    return r.json()


def fetch_userinfo(access_token: str) -> dict:
    r = requests.get(USERINFO_URL, timeout=TIMEOUT, headers={"Authorization": f"Bearer {access_token}"})
    if r.status_code != 200:
        raise GoogleError(f"userinfo failed ({r.status_code})")
    return r.json()


def refresh_access_token(refresh_token: str) -> str:
    s = get_settings()
    r = requests.post(TOKEN_URL, timeout=TIMEOUT, data={
        "client_id": s.google_client_id, "client_secret": s.google_client_secret,
        "refresh_token": refresh_token, "grant_type": "refresh_token",
    })
    if r.status_code != 200:
        raise GoogleError(f"refresh failed ({r.status_code})")
    return r.json()["access_token"]


def calendar_call(method: str, path: str, token: str, json: dict | None = None) -> dict:
    r = requests.request(method, f"{CAL_API}{path}", timeout=TIMEOUT, json=json,
                         headers={"Authorization": f"Bearer {token}"})
    if r.status_code == 404 and method == "DELETE":
        return {}
    if r.status_code >= 400:
        raise GoogleError(f"calendar {method} {path} failed ({r.status_code})")
    return r.json() if r.content else {}


# ---------------- Sign-in ----------------


@router.get("/auth/google/start")
def google_start(request: Request, intent: str = "login", tz: str = "UTC"):
    s = get_settings()
    if not s.google_enabled:
        raise HTTPException(404, "Google sign-in isn't set up yet.")
    if intent not in ("login", "calendar"):
        intent = "login"
    state, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(48)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
    scopes = ["openid", "email", "profile"] + ([CAL_SCOPE] if intent == "calendar" else [])
    params = {
        "client_id": s.google_client_id, "redirect_uri": redirect_uri(), "response_type": "code",
        "scope": " ".join(scopes), "state": state, "code_challenge": challenge, "code_challenge_method": "S256",
        "include_granted_scopes": "true", "prompt": "select_account",
    }
    if intent == "calendar":  # a refresh token lets planx update the calendar later without the user present
        params.update(access_type="offline", prompt="consent")
    resp = RedirectResponse(f"{AUTH_URL}?{urlencode(params)}", status_code=302)
    # The state and PKCE verifier live in a short-lived HttpOnly cookie. Google must send back the same
    # state, which proves the sign-in was started here and not by an attacker's link.
    resp.set_cookie(FLOW_COOKIE, f"{state}|{verifier}|{intent}|{tz[:64]}", max_age=600, httponly=True,
                    secure=s.is_production, samesite="lax", path="/api/auth/google")
    return resp


def _fail(reason: str) -> RedirectResponse:
    log.warning("google sign-in failed: %s", reason)
    resp = RedirectResponse("/login?error=google", status_code=302)
    resp.delete_cookie(FLOW_COOKIE, path="/api/auth/google")
    return resp


@router.get("/auth/google/callback")
def google_callback(request: Request, db: DB, background: BackgroundTasks,
                    code: str = "", state: str = "", error: str = ""):
    flow = request.cookies.get(FLOW_COOKIE, "").split("|")
    if error or not code or len(flow) != 4 or not secrets.compare_digest(flow[0], state):
        return _fail(error or "state mismatch")
    _, verifier, intent, tz = flow
    try:
        tokens = exchange_code(code, verifier)
        info = fetch_userinfo(tokens["access_token"])
    except (GoogleError, KeyError, requests.RequestException) as e:
        return _fail(str(e))
    if not info.get("email_verified") or not info.get("sub") or not info.get("email"):
        return _fail("email not verified")

    try:
        signed_in: User | None = current_user(request, db)
    except HTTPException:
        signed_in = None
    sub, email = str(info["sub"]), str(info["email"]).lower()
    user = db.scalar(select(User).where(User.google_sub == sub))
    if signed_in and user and user.id != signed_in.id:
        return _fail("this Google account belongs to another planx account")
    user = user or signed_in or db.scalar(select(User).where(User.email == email))
    if user is None:
        try:
            ZoneInfo(tz)
        except (ZoneInfoNotFoundError, ValueError):
            tz = "UTC"
        user = User(email=email, name=(info.get("given_name") or info.get("name") or "there")[:80], timezone=tz)
        db.add(user)
    user.google_sub = sub
    granted = tokens.get("scope", "")
    if tokens.get("refresh_token") and CAL_SCOPE in granted:
        user.google_refresh_token = encrypt(tokens["refresh_token"])
    db.commit()

    target = "/today"
    if intent == "calendar":
        if user.google_refresh_token and CAL_SCOPE in granted:
            background.add_task(sync_user_calendar, user.id)
            target = "/settings?calendar=connected"
        else:
            target = "/settings?calendar=denied"
    resp = RedirectResponse(target, status_code=302)
    resp.delete_cookie(FLOW_COOKIE, path="/api/auth/google")
    if not signed_in:
        _start_session(db, user, request, resp)
    return resp


# ---------------- Calendar sync ----------------


def first_occurrence(start: date, days: list[str]) -> date:
    for i in range(7):
        d = start + timedelta(days=i)
        if WEEKDAYS[d.weekday()] in days:
            return d
    return start


def event_body(t: TaskTemplate, phase: GoalPhase, goal: Goal, tz: str) -> dict:
    """A weekly repeating event for one task, from the first matching day to the end of its phase."""
    days = t.days.split(",")
    first = first_occurrence(max(phase.start_date, date.today() - timedelta(days=1)), days)
    h, m = (int(x) for x in t.time_of_day.split(":"))
    start = datetime(first.year, first.month, first.day, h, m)
    end = start + timedelta(minutes=t.minutes)
    byday = ",".join(d[:2].upper() for d in days)
    until = phase.end_date.strftime("%Y%m%dT235959Z")
    return {
        "summary": t.title,
        "description": f"{goal.title} · {phase.name} phase\nTick it off in planx: {get_settings().public_url}/today",
        "start": {"dateTime": start.isoformat(), "timeZone": tz},
        "end": {"dateTime": end.isoformat(), "timeZone": tz},
        "recurrence": [f"RRULE:FREQ=WEEKLY;BYDAY={byday};UNTIL={until}"],
        "reminders": {"useDefault": False, "overrides": [{"method": "popup", "minutes": 10}]},
    }


def _token(user: User) -> str:
    refresh = decrypt(user.google_refresh_token or "")
    if not refresh:
        raise GoogleError("no calendar permission")
    return refresh_access_token(refresh)


def sync_user_calendar(user_id) -> None:
    """Create the planx calendar if needed and add an event for every task that doesn't have one yet."""
    with SessionLocal() as db:
        user = db.get(User, user_id)
        if not user or not user.google_refresh_token:
            return
        try:
            token = _token(user)
            if not user.calendar_id:
                cal = calendar_call("POST", "/calendars", token, {"summary": "planx", "timeZone": user.timezone,
                                                                  "description": "Your daily planx tasks"})
                user.calendar_id = cal["id"]
                db.commit()
            goals = db.scalars(select(Goal).where(Goal.user_id == user.id, Goal.status == "active")).all()
            for g in goals:
                for p in g.phases:
                    if p.end_date < date.today():
                        continue
                    for t in p.tasks:
                        if not t.google_event_id:
                            ev = calendar_call("POST", f"/calendars/{user.calendar_id}/events", token,
                                               event_body(t, p, g, user.timezone))
                            t.google_event_id = ev["id"]
                            db.commit()
        except (GoogleError, KeyError, requests.RequestException) as e:
            log.warning("calendar sync failed for %s: %s", user_id, e)


def remove_goal_events(user_id, goal_id) -> None:
    with SessionLocal() as db:
        user, goal = db.get(User, user_id), db.get(Goal, goal_id)
        if not user or not goal or not user.calendar_id or not user.google_refresh_token:
            return
        try:
            token = _token(user)
            for p in goal.phases:
                for t in p.tasks:
                    if t.google_event_id:
                        calendar_call("DELETE", f"/calendars/{user.calendar_id}/events/{t.google_event_id}", token)
                        t.google_event_id = None
            db.commit()
        except (GoogleError, requests.RequestException) as e:
            log.warning("calendar cleanup failed for %s: %s", user_id, e)


def disconnect(db: Session, user: User) -> None:
    """Forget the calendar permission. The planx calendar stays in Google so nothing the user sees vanishes."""
    refresh = decrypt(user.google_refresh_token or "")
    if refresh:
        try:
            requests.post("https://oauth2.googleapis.com/revoke", timeout=TIMEOUT, data={"token": refresh})
        except requests.RequestException:
            pass
    user.google_refresh_token = None
    user.calendar_id = None
    for t in db.scalars(select(TaskTemplate).join(GoalPhase).join(Goal).where(Goal.user_id == user.id)):
        t.google_event_id = None
    db.commit()


@router.post("/calendar/sync", status_code=202)
def calendar_sync(user: CurrentUser, background: BackgroundTasks):
    if not user.google_refresh_token:
        raise HTTPException(409, "Connect Google Calendar first.")
    background.add_task(sync_user_calendar, user.id)
    return {"ok": True}


@router.delete("/calendar", status_code=204)
def calendar_disconnect(user: CurrentUser, db: DB):
    disconnect(db, user)
