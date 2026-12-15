"""Reminders: web push notifications (free, unlimited) and optional email (Resend free tier).

Nothing here runs on a timer inside planx, because free servers sleep when idle. Instead a free scheduler
(the GitHub Actions workflow in .github/workflows/reminders.yml) calls POST /api/cron/reminders every 30 minutes,
and planx sends whatever is due. Each reminder goes out at most once a day.
"""

from __future__ import annotations

import html
import json
import logging
import re
import secrets
from datetime import datetime, time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

import requests
from fastapi import APIRouter, Header, HTTPException
from pydantic import BaseModel, Field, field_validator
from pywebpush import WebPushException, webpush
from sqlalchemy import delete, select

from .auth import DB, CurrentUser
from .coach import active_goals, streak_info, tasks_on
from .config import get_settings
from .models import PushSubscription, TaskCompletion, User

log = logging.getLogger("planx.reminders")
router = APIRouter(prefix="/api", tags=["reminders"])
SEND_WINDOW_MINUTES = 120  # if the scheduler was down, don't send a morning reminder at lunchtime
HHMM = re.compile(r"^([01]\d|2[0-3]):[0-5]\d$")


# ---------------- Public config and settings ----------------


@router.get("/config")
def public_config():
    """What the app needs to know before login: which optional features are switched on."""
    s = get_settings()
    return {"google": s.google_enabled, "push_public_key": s.vapid_public_key if s.push_enabled else None,
            "email": bool(s.resend_api_key), "payments": s.payments_enabled}


class SettingsIn(BaseModel):
    reminder_morning: str | None = None
    reminder_evening: str | None = None
    email_reminders: bool | None = None
    timezone: str | None = Field(default=None, max_length=64)

    @field_validator("reminder_morning", "reminder_evening")
    @classmethod
    def valid_time(cls, v: str | None) -> str | None:
        if v is None or v == "" or HHMM.match(v):
            return v
        raise ValueError("Use HH:MM, e.g. 08:00")

    @field_validator("timezone")
    @classmethod
    def valid_tz(cls, v: str | None) -> str | None:
        if v is None:
            return v
        try:
            ZoneInfo(v)
        except (ZoneInfoNotFoundError, ValueError):
            raise ValueError("Unknown time zone")
        return v


def settings_json(db, user: User) -> dict:
    subs = db.scalar(select(PushSubscription.id).where(PushSubscription.user_id == user.id).limit(1))
    return {
        "reminder_morning": user.reminder_morning, "reminder_evening": user.reminder_evening,
        "email_reminders": user.email_reminders, "timezone": user.timezone,
        "google_linked": bool(user.google_sub), "calendar_connected": bool(user.google_refresh_token),
        "push_devices": bool(subs),
    }


@router.get("/settings")
def get_user_settings(user: CurrentUser, db: DB):
    return settings_json(db, user)


@router.patch("/settings")
def update_settings(body: SettingsIn, user: CurrentUser, db: DB):
    for field, value in body.model_dump(exclude_none=True).items():
        setattr(user, field, value)
    db.commit()
    return settings_json(db, user)


# ---------------- Push subscriptions ----------------


class PushKeys(BaseModel):
    p256dh: str = Field(max_length=255)
    auth: str = Field(max_length=255)


class PushIn(BaseModel):
    endpoint: str = Field(max_length=1024, pattern=r"^https://")
    keys: PushKeys


@router.post("/push/subscribe", status_code=201)
def subscribe(body: PushIn, user: CurrentUser, db: DB):
    sub = db.scalar(select(PushSubscription).where(PushSubscription.endpoint == body.endpoint))
    if sub is None:
        sub = PushSubscription(endpoint=body.endpoint, user_id=user.id, p256dh="", auth="")
        db.add(sub)
    sub.user_id, sub.p256dh, sub.auth = user.id, body.keys.p256dh, body.keys.auth
    db.commit()
    return {"ok": True}


class EndpointIn(BaseModel):
    endpoint: str = Field(max_length=1024)


@router.post("/push/unsubscribe", status_code=204)
def unsubscribe(body: EndpointIn, user: CurrentUser, db: DB):
    db.execute(delete(PushSubscription).where(PushSubscription.user_id == user.id, PushSubscription.endpoint == body.endpoint))
    db.commit()


@router.post("/push/test")
def push_test(user: CurrentUser, db: DB):
    sent = send_push(db, user, "planx reminders are on 🎉", "This is how planx will nudge you each day.", "/today")
    if not sent:
        raise HTTPException(409, "No device is set up for notifications yet.")
    return {"sent": sent}


# ---------------- Sending ----------------


def push_one(sub: PushSubscription, payload: dict) -> bool | None:
    """Send to one device. Returns None when the device is gone and the subscription should be deleted."""
    s = get_settings()
    try:
        webpush(
            subscription_info={"endpoint": sub.endpoint, "keys": {"p256dh": sub.p256dh, "auth": sub.auth}},
            data=json.dumps(payload),
            vapid_private_key=s.vapid_private_key,
            vapid_claims={"sub": s.vapid_subject},
            ttl=6 * 3600,
        )
        return True
    except WebPushException as e:
        status = e.response.status_code if e.response is not None else None
        if status in (404, 410):
            return None
        log.warning("push failed (%s)", status)
        return False


def send_push(db, user: User, title: str, body: str, url: str) -> int:
    if not get_settings().push_enabled:
        return 0
    sent = 0
    for sub in db.scalars(select(PushSubscription).where(PushSubscription.user_id == user.id)).all():
        ok = push_one(sub, {"title": title, "body": body, "url": url})
        if ok is None:
            db.delete(sub)
        elif ok:
            sent += 1
    db.commit()
    return sent


def send_email(to: str, subject: str, text: str, link: str | None = None) -> bool:
    s = get_settings()
    if not s.resend_api_key:
        return False
    link = link or f"{s.public_url.rstrip('/')}/today"
    body = f"<p>{html.escape(text)}</p><p><a href=\"{html.escape(link)}\">Open planx</a></p>"
    try:
        r = requests.post("https://api.resend.com/emails", timeout=15,
                          headers={"Authorization": f"Bearer {s.resend_api_key}"},
                          json={"from": s.email_from, "to": [to], "subject": subject, "html": body, "text": f"{text}\n\n{link}"})
        return r.status_code < 300
    except requests.RequestException:
        return False


def _due(now: datetime, hhmm: str) -> bool:
    if not hhmm:
        return False
    h, m = (int(x) for x in hhmm.split(":"))
    target = datetime.combine(now.date(), time(h, m), now.tzinfo)
    return 0 <= (now - target).total_seconds() / 60 <= SEND_WINDOW_MINUTES


def run_reminders(db, now_utc: datetime) -> dict:
    counts = {"morning": 0, "evening": 0}
    users = db.scalars(select(User)).all()
    for user in users:
        now = now_utc.astimezone(ZoneInfo(user.timezone))
        today = now.date()
        morning_due = _due(now, user.reminder_morning) and user.last_morning_sent != today
        evening_due = _due(now, user.reminder_evening) and user.last_evening_sent != today
        if not (morning_due or evening_due):
            continue
        goals = active_goals(db, user)
        tasks = tasks_on(goals, today)
        if not tasks:
            continue
        done = set(db.scalars(select(TaskCompletion.template_id).where(TaskCompletion.user_id == user.id, TaskCompletion.day == today)))
        left = [t for t in tasks if t.template.id not in done]
        if morning_due:
            first = tasks[0].template.title
            send_push(db, user, f"Good morning, {user.name} ☀️", f"{len(tasks)} task{'s' if len(tasks) != 1 else ''} today. First up: {first}.", "/today")
            user.last_morning_sent = today
            counts["morning"] += 1
        if evening_due and left:
            streak = streak_info(db, user, goals, today).current
            msg = (f"Your {streak}-day streak is waiting. " if streak else "") + f"{len(left)} task{'s' if len(left) != 1 else ''} left today."
            send_push(db, user, "Keep your streak alive 🔥", msg, "/today")
            if user.email_reminders:
                send_email(user.email, "Your planx tasks for today", msg)
            user.last_evening_sent = today
            counts["evening"] += 1
        elif evening_due:
            user.last_evening_sent = today
        db.commit()
    return counts


@router.post("/cron/reminders")
def cron_reminders(db: DB, x_cron_secret: str = Header(default="")):
    expected = get_settings().cron_secret
    if not expected or not secrets.compare_digest(x_cron_secret, expected):
        raise HTTPException(403, "Forbidden")
    from datetime import timezone

    return run_reminders(db, datetime.now(timezone.utc))
