"""Goal endpoints: draft a plan with AI, save it, list goals, archive a goal."""

import uuid
from datetime import datetime, timedelta, timezone
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .ai import PlanDraft, PlannerError, PlanRequest, get_provider
from .auth import CurrentUser
from .coach import active_goals, create_goal, plan_end_for, user_today
from .config import get_settings
from .db import get_db
from .models import AiRequest, Goal

router = APIRouter(prefix="/api/goals", tags=["goals"])
DB = Annotated[Session, Depends(get_db)]


class GoalInput(BaseModel):
    goal: str = Field(min_length=3, max_length=300)
    days_per_week: int = Field(ge=1, le=7)
    minutes_per_day: int = Field(ge=5, le=240)
    details: str = Field(default="", max_length=500)


class DraftOut(BaseModel):
    plan: PlanDraft
    provider: str
    start_date: str
    end_date: str


class SaveIn(GoalInput):
    plan: PlanDraft
    provider: str = Field(default="", max_length=16)


def _goal_limit(user) -> int:
    s = get_settings()
    return s.pro_goal_limit if user.plan == "pro" else s.free_goal_limit


def _check_goal_limit(db: Session, user) -> None:
    count = db.scalar(select(func.count()).select_from(Goal).where(Goal.user_id == user.id, Goal.status == "active"))
    if (count or 0) >= _goal_limit(user):
        raise HTTPException(
            402,
            "Free accounts have 1 active goal. Upgrade to Pro for more goals."
            if user.plan != "pro" else "You've reached the goal limit.",
        )


@router.post("/draft", response_model=DraftOut)
def draft(body: GoalInput, user: CurrentUser, db: DB):
    """Ask the AI for a plan. Nothing is saved until the user accepts it."""
    _check_goal_limit(db, user)
    s = get_settings()
    cap = s.pro_ai_drafts_per_day if user.plan == "pro" else s.free_ai_drafts_per_day
    since = datetime.now(timezone.utc) - timedelta(days=1)
    used = db.scalar(select(func.count()).select_from(AiRequest).where(AiRequest.user_id == user.id, AiRequest.created_at >= since))
    if (used or 0) >= cap:
        raise HTTPException(429, "You've made a lot of plans today. Try again tomorrow.")

    today = user_today(user)
    end = plan_end_for(today)
    try:
        provider = get_provider()
        plan = provider.draft_plan(PlanRequest(body.goal, body.days_per_week, body.minutes_per_day, today, end, body.details))
    except PlannerError as e:
        raise HTTPException(503, str(e))
    db.add(AiRequest(user_id=user.id, provider=provider.name))
    db.commit()
    return DraftOut(plan=plan, provider=provider.name, start_date=today.isoformat(), end_date=end.isoformat())


@router.post("", status_code=201)
def save(body: SaveIn, user: CurrentUser, db: DB, background: BackgroundTasks):
    _check_goal_limit(db, user)
    try:
        plan = body.plan.cleaned()
    except PlannerError as e:
        raise HTTPException(422, str(e))
    goal = create_goal(db, user, plan, input_text=body.goal, days_per_week=body.days_per_week,
                       minutes_per_day=body.minutes_per_day, provider=body.provider)
    if user.google_refresh_token:  # put the new tasks on the user's planx calendar
        from .google import sync_user_calendar

        background.add_task(sync_user_calendar, user.id)
    return {"id": str(goal.id)}


@router.get("")
def list_goals(user: CurrentUser, db: DB):
    today = user_today(user)
    out = []
    for g in active_goals(db, user):
        current = next((p for p in g.phases if p.start_date <= today <= p.end_date), None)
        out.append({
            "id": str(g.id), "title": g.title, "why": g.why, "success_metric": g.success_metric, "color": g.color,
            "start_date": g.start_date.isoformat(), "end_date": g.end_date.isoformat(),
            "current_phase": current.idx if current else None,
            "phases": [
                {"name": p.name, "focus": p.focus, "milestone": p.milestone,
                 "start_date": p.start_date.isoformat(), "end_date": p.end_date.isoformat(),
                 "tasks": [{"title": t.title, "minutes": t.minutes, "days": t.days.split(","), "time_of_day": t.time_of_day} for t in p.tasks]}
                for p in g.phases
            ],
        })
    return {"goals": out, "limit": _goal_limit(user)}


@router.delete("/{goal_id}", status_code=204)
def archive(goal_id: uuid.UUID, user: CurrentUser, db: DB, background: BackgroundTasks):
    goal = db.get(Goal, goal_id)
    if goal is None or goal.user_id != user.id:
        raise HTTPException(404, "Goal not found")
    goal.status = "archived"
    db.commit()
    if user.calendar_id:
        from .google import remove_goal_events

        background.add_task(remove_goal_events, user.id, goal.id)
