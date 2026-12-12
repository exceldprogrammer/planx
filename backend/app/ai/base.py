"""What every AI provider must return, and the instructions they all share.

Keeping one schema and one prompt means switching provider never changes the rest of the app.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Protocol

from pydantic import BaseModel, Field

WEEKDAYS = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]


class PlannerError(RuntimeError):
    """A problem the user should see in plain words (bad key, quota used up, unreadable reply)."""


class DailyTask(BaseModel):
    title: str = Field(description="Short, concrete task, at most 60 characters, e.g. 'Easy run, 3 km'")
    minutes: int = Field(description="Minutes the task takes")
    days: list[str] = Field(description="Weekdays to do it, from: mon, tue, wed, thu, fri, sat, sun")
    time_of_day: str = Field(description="Suggested start time, 24-hour HH:MM")


class Phase(BaseModel):
    name: str = Field(description="One or two words, e.g. 'Base', 'Build', 'Peak'")
    focus: str = Field(description="One sentence on what this phase is about")
    milestone: str = Field(description="A checkable result to reach by the end of the phase")
    daily_tasks: list[DailyTask] = Field(description="1 to 4 recurring tasks for this phase")


class PlanDraft(BaseModel):
    title: str = Field(description="The goal restated clearly in at most 60 characters")
    why: str = Field(description="Why this goal matters, one sentence")
    success_metric: str = Field(description="How the user knows they achieved it")
    phases: list[Phase] = Field(description="Exactly 4 phases that build on each other")
    first_week_tip: str = Field(description="One encouraging, practical tip for the first week")

    def cleaned(self) -> "PlanDraft":
        """Never trust AI output blindly: clamp sizes and drop anything malformed."""
        phases = []
        for p in self.phases[:4]:
            tasks = []
            for t in p.daily_tasks[:4]:
                days = [d for d in (x.strip().lower()[:3] for x in t.days) if d in WEEKDAYS]
                tasks.append(
                    DailyTask(
                        title=t.title.strip()[:80] or "Work on your goal",
                        minutes=max(5, min(int(t.minutes), 240)),
                        days=sorted(set(days), key=WEEKDAYS.index) or ["mon", "wed", "fri"],
                        time_of_day=_clean_time(t.time_of_day),
                    )
                )
            if tasks:
                phases.append(Phase(name=p.name.strip()[:30], focus=p.focus.strip()[:300],
                                    milestone=p.milestone.strip()[:300], daily_tasks=tasks))
        if not phases:
            raise PlannerError("The AI returned a plan with no tasks. Please try again.")
        return PlanDraft(
            title=self.title.strip()[:80],
            why=self.why.strip()[:300],
            success_metric=self.success_metric.strip()[:300],
            phases=phases,
            first_week_tip=self.first_week_tip.strip()[:300],
        )


def _clean_time(v: str) -> str:
    try:
        h, m = (int(x) for x in v.strip()[:5].split(":"))
        if 0 <= h < 24 and 0 <= m < 60:
            return f"{h:02d}:{m:02d}"
    except ValueError:
        pass
    return "07:00"


@dataclass
class PlanRequest:
    goal: str
    days_per_week: int
    minutes_per_day: int
    start: date
    end: date
    details: str = ""


SYSTEM_PROMPT = """You are planx, a warm but practical goal coach. People usually quit yearly goals within weeks
because the plan is too big. Your job is to make the goal doable every single day.

Rules:
- Split the time from the start date to the end date into exactly 4 phases that build on each other.
- Each phase has 1 to 4 small recurring daily tasks with weekdays and a suggested start time.
- Respect the user's limits: tasks fall on about the number of days per week they gave, and the tasks on any one day
  add up to no more than their minutes per day. Start easy in phase 1 and grow gradually.
- Tasks must be concrete actions someone can tick off today ("Read 15 pages"), never vague ("Work on reading").
- Write in plain, friendly English with no hype."""


def build_user_prompt(r: PlanRequest) -> str:
    lines = [
        f"My goal: {r.goal}",
        f"Start date: {r.start.isoformat()} ({r.start.strftime('%A')})",
        f"End date: {r.end.isoformat()}",
        f"Days per week I can work on it: {r.days_per_week}",
        f"Minutes per day I can give it: {r.minutes_per_day}",
    ]
    if r.details.strip():
        lines.append(f"More about me: {r.details.strip()}")
    return "\n".join(lines)


class PlanProvider(Protocol):
    name: str

    def draft_plan(self, request: PlanRequest) -> PlanDraft: ...
