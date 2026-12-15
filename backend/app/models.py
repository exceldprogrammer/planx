"""Database tables. Each class is one table; Alembic turns changes here into migrations."""

import uuid
from datetime import date, datetime, timezone

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, UniqueConstraint, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    email: Mapped[str] = mapped_column(String(320), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(80))
    # Never the password itself: an Argon2 hash that can't be reversed.
    password_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Needed so "today" and streaks follow the user's own midnight, not the server's.
    timezone: Mapped[str] = mapped_column(String(64), default="UTC")
    # "pro" here is a manual, never-ending upgrade (for you, testers, giveaways). Paid Pro uses pro_until.
    tier: Mapped[str] = mapped_column(String(16), default="free")
    # Payments (Paystack)
    pro_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    pro_interval: Mapped[str | None] = mapped_column(String(16), nullable=True)  # monthly | yearly
    subscription_status: Mapped[str | None] = mapped_column(String(16), nullable=True)  # active | non-renewing | cancelled
    paystack_customer_code: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    paystack_subscription_code: Mapped[str | None] = mapped_column(String(64), nullable=True)
    paystack_email_token: Mapped[str | None] = mapped_column(String(64), nullable=True)
    extra_restores: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # Google sign-in and Calendar
    google_sub: Mapped[str | None] = mapped_column(String(64), unique=True, nullable=True)
    google_refresh_token: Mapped[str | None] = mapped_column(String(1024), nullable=True)  # encrypted
    calendar_id: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # Reminders ("HH:MM" in the user's time zone; empty = off)
    reminder_morning: Mapped[str] = mapped_column(String(5), default="08:00")
    reminder_evening: Mapped[str] = mapped_column(String(5), default="20:00")
    email_reminders: Mapped[bool] = mapped_column(Boolean, default=False)
    last_morning_sent: Mapped[date | None] = mapped_column(Date, nullable=True)
    last_evening_sent: Mapped[date | None] = mapped_column(Date, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    sessions: Mapped[list["AuthSession"]] = relationship(back_populates="user", cascade="all, delete-orphan")

    @property
    def plan(self) -> str:
        """The plan in force right now: "pro" while a paid period (or a manual upgrade) lasts, else "free"."""
        if self.tier == "pro":
            return "pro"
        if self.pro_until:
            until = self.pro_until if self.pro_until.tzinfo else self.pro_until.replace(tzinfo=timezone.utc)
            if until > utcnow():
                return "pro"
        return "free"


class AuthSession(Base):
    """A logged-in device. We store only a hash of the cookie, so a leaked database can't log anyone in."""

    __tablename__ = "auth_sessions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    user_agent: Mapped[str] = mapped_column(String(255), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    user: Mapped[User] = relationship(back_populates="sessions")


# ---------------- Step 2: goals, daily tasks, streaks ----------------


class Goal(Base):
    __tablename__ = "goals"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(120))
    why: Mapped[str] = mapped_column(String(400), default="")
    success_metric: Mapped[str] = mapped_column(String(400), default="")
    input_text: Mapped[str] = mapped_column(String(500))  # what the user typed
    days_per_week: Mapped[int] = mapped_column(Integer)
    minutes_per_day: Mapped[int] = mapped_column(Integer)
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)
    color: Mapped[int] = mapped_column(Integer, default=0)  # 0 = accent, 1 = goal2, ...
    status: Mapped[str] = mapped_column(String(16), default="active")  # active | archived
    provider: Mapped[str] = mapped_column(String(16), default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    phases: Mapped[list["GoalPhase"]] = relationship(
        back_populates="goal", cascade="all, delete-orphan", order_by="GoalPhase.idx"
    )


class GoalPhase(Base):
    __tablename__ = "goal_phases"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    goal_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("goals.id", ondelete="CASCADE"), index=True)
    idx: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(40))
    focus: Mapped[str] = mapped_column(String(400), default="")
    milestone: Mapped[str] = mapped_column(String(400), default="")
    start_date: Mapped[date] = mapped_column(Date)
    end_date: Mapped[date] = mapped_column(Date)

    goal: Mapped[Goal] = relationship(back_populates="phases")
    tasks: Mapped[list["TaskTemplate"]] = relationship(back_populates="phase", cascade="all, delete-orphan")


class TaskTemplate(Base):
    """A recurring task, e.g. "Read 15 pages" on mon/wed/fri at 07:00, during one phase."""

    __tablename__ = "task_templates"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    phase_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("goal_phases.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(120))
    minutes: Mapped[int] = mapped_column(Integer)
    days: Mapped[str] = mapped_column(String(40))  # "mon,wed,fri"
    time_of_day: Mapped[str] = mapped_column(String(5), default="07:00")
    google_event_id: Mapped[str | None] = mapped_column(String(255), nullable=True)

    phase: Mapped[GoalPhase] = relationship(back_populates="tasks")


class TaskCompletion(Base):
    __tablename__ = "task_completions"
    __table_args__ = (UniqueConstraint("template_id", "day"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    template_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("task_templates.id", ondelete="CASCADE"))
    day: Mapped[date] = mapped_column(Date, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class DayRecord(Base):
    """One row per day the streak was kept: "complete" (all tasks done) or "restored" (a restore was used)."""

    __tablename__ = "day_records"
    __table_args__ = (UniqueConstraint("user_id", "day"),)

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    day: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class AiRequest(Base):
    """A log of AI calls, used to cap how many plans one person can generate per day."""

    __tablename__ = "ai_requests"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    provider: Mapped[str] = mapped_column(String(16))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


# ---------------- Step 3: reminders ----------------


class PushSubscription(Base):
    """One phone or browser that agreed to receive planx notifications."""

    __tablename__ = "push_subscriptions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    endpoint: Mapped[str] = mapped_column(String(1024), unique=True)
    p256dh: Mapped[str] = mapped_column(String(255))
    auth: Mapped[str] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


# ---------------- Step 4: payments ----------------


class Payment(Base):
    """Every successful payment, keyed by Paystack's reference so a repeated webhook is never applied twice."""

    __tablename__ = "payments"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    reference: Mapped[str] = mapped_column(String(100), unique=True)
    kind: Mapped[str] = mapped_column(String(16))  # monthly | yearly | restores
    amount: Mapped[int] = mapped_column(Integer)  # in kobo (₦1 = 100 kobo)
    currency: Mapped[str] = mapped_column(String(8))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class PasswordReset(Base):
    """A one-time, one-hour link to set a new password. Only a hash of the token is stored."""

    __tablename__ = "password_resets"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    used: Mapped[bool] = mapped_column(Boolean, default=False)


class AppKey(Base):
    """Keys planx creates for itself on first start (e.g. push notification keys), so there's less to set up."""

    __tablename__ = "app_keys"

    name: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(String(1024))  # encrypted
