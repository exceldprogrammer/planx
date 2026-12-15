"""The rules of planx: which tasks fall on a day, how streaks are counted, and how restores work.

Everything here works on the user's own calendar day (their time zone), so a streak never breaks
because the server lives somewhere else.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from .ai.base import WEEKDAYS, PlanDraft
from .config import get_settings
from .models import DayRecord, Goal, GoalPhase, TaskTemplate, User

RESTORE_WINDOW_DAYS = 7  # a missed day can be restored up to a week later


def user_today(user: User) -> date:
    return datetime.now(ZoneInfo(user.timezone)).date()


def plan_end_for(today: date) -> date:
    """Plans run to the end of the year; from November on, to the end of next year."""
    return date(today.year + (1 if today.month >= 11 else 0), 12, 31)


def split_phases(start: date, end: date, count: int) -> list[tuple[date, date]]:
    total = (end - start).days + 1
    out, cursor = [], start
    for i in range(count):
        length = round(total * (i + 1) / count) - round(total * i / count)
        last = end if i == count - 1 else cursor + timedelta(days=max(length, 1) - 1)
        out.append((cursor, last))
        cursor = last + timedelta(days=1)
    return out


def create_goal(db: Session, user: User, draft: PlanDraft, *, input_text: str, days_per_week: int,
                minutes_per_day: int, provider: str) -> Goal:
    today = user_today(user)
    end = plan_end_for(today)
    active = db.scalar(select(func.count()).select_from(Goal).where(Goal.user_id == user.id, Goal.status == "active"))
    goal = Goal(
        user_id=user.id, title=draft.title, why=draft.why, success_metric=draft.success_metric,
        input_text=input_text[:500], days_per_week=days_per_week, minutes_per_day=minutes_per_day,
        start_date=today, end_date=end, color=(active or 0) % 2, provider=provider,
    )
    for i, (p, (s, e)) in enumerate(zip(draft.phases, split_phases(today, end, len(draft.phases)))):
        phase = GoalPhase(idx=i, name=p.name, focus=p.focus, milestone=p.milestone, start_date=s, end_date=e)
        phase.tasks = [
            TaskTemplate(title=t.title, minutes=t.minutes, days=",".join(t.days), time_of_day=t.time_of_day)
            for t in p.daily_tasks
        ]
        goal.phases.append(phase)
    db.add(goal)
    db.commit()
    return goal


def active_goals(db: Session, user: User) -> list[Goal]:
    return list(
        db.scalars(
            select(Goal)
            .where(Goal.user_id == user.id, Goal.status == "active")
            .options(selectinload(Goal.phases).selectinload(GoalPhase.tasks))
            .order_by(Goal.created_at)
        )
    )


@dataclass
class ScheduledTask:
    template: TaskTemplate
    goal: Goal
    phase: GoalPhase


def tasks_on(goals: list[Goal], day: date) -> list[ScheduledTask]:
    weekday = WEEKDAYS[day.weekday()]
    out = []
    for g in goals:
        if not (g.start_date <= day <= g.end_date):
            continue
        for p in g.phases:
            if p.start_date <= day <= p.end_date:
                out += [ScheduledTask(t, g, p) for t in p.tasks if weekday in t.days.split(",")]
    return sorted(out, key=lambda s: (s.template.time_of_day, s.goal.created_at))


@dataclass
class StreakInfo:
    current: int
    today_complete: bool
    missed_day: date | None  # the most recent day that broke the streak, if it can still be restored
    streak_if_restored: int
    restores_used: int
    restores_limit: int
    extra_restores: int = 0  # bought restore packs; used after the monthly ones run out, never expire

    @property
    def restores_left(self) -> int:
        return max(self.restores_limit - self.restores_used, 0) + self.extra_restores

    @property
    def can_restore(self) -> bool:
        return self.missed_day is not None and self.streak_if_restored > 0 and self.restores_left > 0


def restores_limit(user: User) -> int:
    s = get_settings()
    return s.pro_restores_per_month if user.plan == "pro" else s.free_restores_per_month


def restores_used_this_month(db: Session, user: User, today: date) -> int:
    tz = ZoneInfo(user.timezone)
    month_start = datetime.combine(today.replace(day=1), time.min, tz).astimezone(timezone.utc)
    return db.scalar(
        select(func.count()).select_from(DayRecord).where(
            DayRecord.user_id == user.id, DayRecord.status == "restored", DayRecord.created_at >= month_start
        )
    ) or 0


def _chain(goals: list[Goal], kept: set[date], start_day: date, earliest: date) -> tuple[int, date | None]:
    """Walk back from start_day. Days with no tasks don't break the chain (rest days)."""
    count, d = 0, start_day
    while d >= earliest:
        if d in kept:
            count += 1
        elif tasks_on(goals, d):
            return count, d
        d -= timedelta(days=1)
    return count, None


def streak_info(db: Session, user: User, goals: list[Goal] | None = None, today: date | None = None) -> StreakInfo:
    today = today or user_today(user)
    goals = goals if goals is not None else active_goals(db, user)
    used, limit = restores_used_this_month(db, user, today), restores_limit(user)
    if not goals:
        return StreakInfo(0, False, None, 0, used, limit, user.extra_restores or 0)
    earliest = min(g.start_date for g in goals)
    kept = set(db.scalars(select(DayRecord.day).where(DayRecord.user_id == user.id, DayRecord.day >= earliest)))
    today_complete = today in kept
    count, broken = _chain(goals, kept, today - timedelta(days=1), earliest)
    current = count + (1 if today_complete else 0)
    missed, if_restored = None, 0
    if broken and (today - broken).days <= RESTORE_WINDOW_DAYS:
        before, _ = _chain(goals, kept, broken - timedelta(days=1), earliest)
        if before > 0:
            missed, if_restored = broken, before + 1 + current
    return StreakInfo(current, today_complete, missed, if_restored, used, limit, user.extra_restores or 0)


def refresh_day(db: Session, user: User, day: date, all_done: bool) -> None:
    """Mark the day complete when every task is ticked, and unmark it if one is unticked."""
    rec = db.scalar(select(DayRecord).where(DayRecord.user_id == user.id, DayRecord.day == day))
    if all_done and rec is None:
        db.add(DayRecord(user_id=user.id, day=day, status="complete"))
    elif not all_done and rec is not None and rec.status == "complete":
        db.delete(rec)
    db.commit()
