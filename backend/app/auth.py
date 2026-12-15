"""Sign up, log in, log out, and "who am I". Sessions live in an HttpOnly cookie that JavaScript can't read."""

from datetime import datetime, timedelta, timezone
from typing import Annotated
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request, Response, status
from pydantic import BaseModel, EmailStr, Field, field_validator
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .config import get_settings
from .db import get_db
from .models import AuthSession, PasswordReset, User
from .ratelimit import email_limiter, login_limiter, reset_limiter, signup_limiter
from .security import hash_password, hash_token, new_session_token, verify_password

router = APIRouter(prefix="/api/auth", tags=["auth"])
DB = Annotated[Session, Depends(get_db)]


class SignupIn(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
    timezone: str = "UTC"

    @field_validator("name")
    @classmethod
    def strip_name(cls, v: str) -> str:
        v = v.strip()
        if not v:
            raise ValueError("Name is required")
        return v

    @field_validator("timezone")
    @classmethod
    def valid_tz(cls, v: str) -> str:
        try:
            ZoneInfo(v)
        except (ZoneInfoNotFoundError, ValueError):
            return "UTC"
        return v


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(max_length=128)


class UserOut(BaseModel):
    id: str
    name: str
    email: str
    timezone: str
    tier: str

    @classmethod
    def of(cls, u: User) -> "UserOut":
        return cls(id=str(u.id), name=u.name, email=u.email, timezone=u.timezone, tier=u.plan)


def _client_ip(request: Request) -> str:
    # Render/Fly put the real visitor address first in X-Forwarded-For.
    fwd = request.headers.get("x-forwarded-for")
    return fwd.split(",")[0].strip() if fwd else (request.client.host if request.client else "unknown")


def _start_session(db: Session, user: User, request: Request, response: Response) -> None:
    s = get_settings()
    token = new_session_token()
    db.add(
        AuthSession(
            user_id=user.id,
            token_hash=hash_token(token),
            user_agent=request.headers.get("user-agent", "")[:255],
            expires_at=datetime.now(timezone.utc) + timedelta(days=s.session_days),
        )
    )
    db.commit()
    response.set_cookie(
        s.cookie_name,
        token,
        max_age=s.session_days * 86400,
        httponly=True,  # JavaScript (and any injected script) can't read it
        secure=s.is_production,  # only sent over HTTPS in production
        samesite="lax",  # not sent on cross-site form posts (blocks CSRF)
        path="/",
    )


def current_user(request: Request, db: DB) -> User:
    token = request.cookies.get(get_settings().cookie_name)
    if token:
        sess = db.scalar(select(AuthSession).where(AuthSession.token_hash == hash_token(token)))
        if sess:
            expires = sess.expires_at if sess.expires_at.tzinfo else sess.expires_at.replace(tzinfo=timezone.utc)
            if expires > datetime.now(timezone.utc):
                return sess.user
            db.delete(sess)
            db.commit()
    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Not logged in")


CurrentUser = Annotated[User, Depends(current_user)]


@router.post("/signup", response_model=UserOut, status_code=201)
def signup(body: SignupIn, request: Request, response: Response, db: DB):
    if not signup_limiter.allow(_client_ip(request)):
        raise HTTPException(429, "Too many sign-ups from this network. Try again later.")
    user = User(
        email=body.email.lower(),
        name=body.name,
        password_hash=hash_password(body.password),
        timezone=body.timezone,
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "An account with this email already exists. Try logging in.")
    _start_session(db, user, request, response)
    return UserOut.of(user)


@router.post("/login", response_model=UserOut)
def login(body: LoginIn, request: Request, response: Response, db: DB):
    email = body.email.lower()
    # Two limits: per network+email, and per email alone (so faking your network address doesn't help).
    if not login_limiter.allow(f"{_client_ip(request)}|{email}") or not email_limiter.allow(email):
        raise HTTPException(429, "Too many attempts. Wait 15 minutes and try again.")
    user = db.scalar(select(User).where(User.email == email))
    if not verify_password(body.password, user.password_hash if user else None) or user is None:
        # Same message either way, so nobody can test which emails have accounts.
        raise HTTPException(401, "Email or password is incorrect.")
    _start_session(db, user, request, response)
    return UserOut.of(user)


@router.post("/logout", status_code=204)
def logout(request: Request, response: Response, db: DB):
    s = get_settings()
    token = request.cookies.get(s.cookie_name)
    if token:
        db.execute(delete(AuthSession).where(AuthSession.token_hash == hash_token(token)))
        db.commit()
    response.delete_cookie(s.cookie_name, path="/")


@router.get("/me", response_model=UserOut)
def me(user: CurrentUser):
    return UserOut.of(user)


# ---------------- Forgotten password ----------------


class ForgotIn(BaseModel):
    email: EmailStr


@router.post("/forgot", status_code=202)
def forgot(body: ForgotIn, request: Request, db: DB, background: BackgroundTasks):
    """Emails a reset link. Always answers the same way, so nobody can learn which emails have accounts."""
    from .reminders import send_email

    email = body.email.lower()
    if not reset_limiter.allow(f"{_client_ip(request)}|{email}"):
        raise HTTPException(429, "Too many requests. Try again later.")
    user = db.scalar(select(User).where(User.email == email))
    if user:
        token = new_session_token()
        db.add(PasswordReset(user_id=user.id, token_hash=hash_token(token),
                             expires_at=datetime.now(timezone.utc) + timedelta(hours=1)))
        db.commit()
        link = f"{get_settings().public_url.rstrip('/')}/reset?token={token}"
        # Sent after the response, so the reply takes the same time whether or not the account exists.
        background.add_task(send_email, user.email, "Reset your planx password",
                            f"Someone (hopefully you) asked to reset your planx password. This link works for 1 hour: {link}",
                            link=link)
    return {"ok": True}


class ResetIn(BaseModel):
    token: str = Field(max_length=100)
    password: str = Field(min_length=10, max_length=128)


@router.post("/reset", response_model=UserOut)
def reset(body: ResetIn, request: Request, response: Response, db: DB):
    row = db.scalar(select(PasswordReset).where(PasswordReset.token_hash == hash_token(body.token)))
    expires = row.expires_at if row and row.expires_at.tzinfo else (row.expires_at.replace(tzinfo=timezone.utc) if row else None)
    if row is None or row.used or expires < datetime.now(timezone.utc):
        raise HTTPException(400, "This reset link has expired. Ask for a new one.")
    user = db.get(User, row.user_id)
    row.used = True
    user.password_hash = hash_password(body.password)
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))  # log out every other device
    db.commit()
    _start_session(db, user, request, response)
    return UserOut.of(user)


# ---------------- Delete account ----------------


class DeleteIn(BaseModel):
    confirm: str


@router.post("/delete-account", status_code=204)
def delete_account(body: DeleteIn, user: CurrentUser, response: Response, db: DB):
    """Deletes the account and everything in it (goals, tasks, streaks, devices). Cannot be undone."""
    if body.confirm != "DELETE":
        raise HTTPException(422, 'Type DELETE to confirm.')
    if user.google_refresh_token:
        from .google import disconnect

        disconnect(db, user)
    if user.paystack_subscription_code and user.paystack_email_token:  # stop future charges
        from .billing import PaystackError, paystack

        try:
            paystack("POST", "/subscription/disable",
                     {"code": user.paystack_subscription_code, "token": user.paystack_email_token})
        except PaystackError:
            raise HTTPException(502, "Couldn't cancel your subscription with Paystack. Please try again.")
    db.delete(user)
    db.commit()
    response.delete_cookie(get_settings().cookie_name, path="/")
