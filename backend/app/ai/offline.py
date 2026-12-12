"""A no-AI planner used when no key is set. It keeps the app usable (and testable) for free.

The plan is generic: the same gentle ramp-up for any goal. Real AI plans are far better.
"""

from .base import WEEKDAYS, DailyTask, Phase, PlanDraft, PlanRequest

SPREAD = {
    1: ["sat"], 2: ["tue", "sat"], 3: ["mon", "wed", "fri"], 4: ["mon", "tue", "thu", "sat"],
    5: ["mon", "tue", "wed", "thu", "fri"], 6: WEEKDAYS[:6], 7: WEEKDAYS,
}


class OfflineProvider:
    name = "offline"

    def draft_plan(self, request: PlanRequest) -> PlanDraft:
        days = SPREAD[max(1, min(request.days_per_week, 7))]
        m = request.minutes_per_day
        goal = request.goal.strip().rstrip(".")
        steps = [
            ("Start", "Build the habit with small, easy sessions.", 0.5, "Show up on every planned day for 3 weeks"),
            ("Build", "Increase time and consistency.", 0.75, "Complete a full month without missing a day"),
            ("Push", "Work at full effort on your planned days.", 1.0, "Reach a clear midpoint result for your goal"),
            ("Finish", "Keep the rhythm and finish strong.", 1.0, f"Achieve: {goal}"),
        ]
        phases = [
            Phase(
                name=name,
                focus=focus,
                milestone=milestone,
                daily_tasks=[
                    DailyTask(title=f"Work on: {goal}"[:60], minutes=max(5, int(m * share * 0.8)), days=days, time_of_day="07:00"),
                    DailyTask(title="Note today's progress", minutes=5, days=days, time_of_day="21:00"),
                ],
            )
            for name, focus, share, milestone in steps
        ]
        return PlanDraft(
            title=goal[:60],
            why="You chose this goal for the year; small daily steps will get you there.",
            success_metric=f"By {request.end:%B %Y}: {goal}",
            phases=phases,
            first_week_tip="Keep this week easy. The goal is to show up, not to be perfect.",
        ).cleaned()
