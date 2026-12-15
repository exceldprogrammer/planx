"""The Today screen: today's tasks, ticking them off, the streak, and restores."""

import uuid
from datetime import timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .auth import CurrentUser
from .coach import active_goals, refresh_day, streak_info, tasks_on, user_today
from .db import get_db
from .models import DayRecord, TaskCompletion

router = APIRouter(prefix="/api", tags=["today"])
DB = Annotated[Session, Depends(get_db)]


def _streak_json(info):
    return {
        "current": info.current,
        "today_complete": info.today_complete,
        "restores_used": info.restores_used,
        "restores_limit": info.restores_limit,
        "restores_left": info.restores_left,
        "extra_restores": info.extra_restores,
        "can_restore": info.can_restore,
        "missed_day": info.missed_day.isoformat() if info.missed_day else None,
        "streak_if_restored": info.streak_if_restored,
    }


def _today_payload(db: Session, user):
    today = user_today(user)
    goals = active_goals(db, user)
    scheduled = tasks_on(goals, today)
    done = set(db.scalars(select(TaskCompletion.template_id).where(TaskCompletion.user_id == user.id, TaskCompletion.day == today)))
    monday = today - timedelta(days=today.weekday())
    kept = set(db.scalars(select(DayRecord.day).where(DayRecord.user_id == user.id, DayRecord.day >= monday)))
    week = []
    for i in range(7):  # Monday to Sunday of this week, for the little week strip
        d = monday + timedelta(days=i)
        week.append({"date": d.isoformat(), "has_tasks": bool(tasks_on(goals, d)), "kept": d in kept})
    return {
        "date": today.isoformat(),
        "has_goals": bool(goals),
        "tasks": [
            {
                "id": str(s.template.id), "title": s.template.title, "minutes": s.template.minutes,
                "time_of_day": s.template.time_of_day, "goal_id": str(s.goal.id), "goal_title": s.goal.title,
                "color": s.goal.color, "phase": s.phase.name, "done": s.template.id in done,
            }
            for s in scheduled
        ],
        "week": week,
        "streak": _streak_json(streak_info(db, user, goals, today)),
    }


@router.get("/today")
def get_today(user: CurrentUser, db: DB):
    return _today_payload(db, user)


@router.post("/today/tasks/{task_id}/toggle")
def toggle_task(task_id: uuid.UUID, user: CurrentUser, db: DB):
    today = user_today(user)
    goals = active_goals(db, user)
    scheduled = {s.template.id for s in tasks_on(goals, today)}
    if task_id not in scheduled:  # also stops anyone ticking another user's tasks
        raise HTTPException(404, "That task isn't on today's list.")
    removed = db.execute(
        delete(TaskCompletion).where(TaskCompletion.user_id == user.id, TaskCompletion.template_id == task_id, TaskCompletion.day == today)
    ).rowcount
    if not removed:
        db.add(TaskCompletion(user_id=user.id, template_id=task_id, day=today))
    try:
        db.commit()
    except IntegrityError:  # a double tap from two devices; the task is already done
        db.rollback()
    done = set(db.scalars(select(TaskCompletion.template_id).where(TaskCompletion.user_id == user.id, TaskCompletion.day == today)))
    refresh_day(db, user, today, all_done=scheduled <= done)
    return _today_payload(db, user)


@router.post("/streak/restore")
def restore(user: CurrentUser, db: DB):
    info = streak_info(db, user)
    if info.restores_left <= 0:
        raise HTTPException(402, "No restores left this month." + (" Pro gives you 5 a month." if user.plan != "pro" else ""))
    if not info.can_restore or info.missed_day is None:
        raise HTTPException(409, "There's no missed day to restore.")
    if info.restores_used >= info.restores_limit:  # monthly ones are used up: spend a bought one
        user.extra_restores -= 1
    db.add(DayRecord(user_id=user.id, day=info.missed_day, status="restored"))
    db.commit()
    return _today_payload(db, user)
