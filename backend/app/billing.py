"""Pro subscriptions and restore packs, paid with Paystack.

How a payment flows:
1. The app asks POST /api/billing/checkout; planx asks Paystack for a checkout page and sends the user there.
2. The user pays on Paystack's page (planx never sees card details).
3. Paystack sends the user back to /upgrade?reference=..., and the app asks planx to verify it with Paystack.
4. Paystack also calls our webhook for every payment, including monthly renewals. The webhook is signed with
   our secret key, so nobody can fake one. Each payment reference is applied only once, whichever arrives first.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import logging
from datetime import datetime, timedelta, timezone

import requests
from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .auth import DB, CurrentUser
from .config import get_settings
from .models import Payment, User, utcnow

log = logging.getLogger("planx.billing")
router = APIRouter(prefix="/api", tags=["billing"])
API = "https://api.paystack.co"
PERIOD = {"monthly": timedelta(days=31), "yearly": timedelta(days=366)}  # a day of grace for renewals


class PaystackError(RuntimeError):
    pass


def paystack(method: str, path: str, json_body: dict | None = None) -> dict:
    s = get_settings()
    try:
        r = requests.request(method, f"{API}{path}", json=json_body, timeout=20,
                             headers={"Authorization": f"Bearer {s.paystack_secret_key}"})
        data = r.json()
    except (requests.RequestException, ValueError) as e:
        raise PaystackError("Paystack couldn't be reached") from e
    if r.status_code >= 400 or not data.get("status"):
        raise PaystackError(data.get("message", f"Paystack error {r.status_code}"))
    return data["data"]


def price_of(kind: str) -> int:
    s = get_settings()
    return {"monthly": s.price_monthly_kobo, "yearly": s.price_yearly_kobo, "restores": s.price_restore_pack_kobo}[kind]


def kind_for_plan(plan_code: str | None) -> str | None:
    s = get_settings()
    return {s.paystack_plan_monthly: "monthly", s.paystack_plan_yearly: "yearly"}.get(plan_code or "")


# ---------------- Applying a payment ----------------


def apply_charge(db: Session, data: dict) -> str:
    """Give the user what they paid for. Safe to call more than once for the same payment."""
    if data.get("status") != "success" or data.get("currency") != "NGN":
        return "ignored"
    reference = str(data.get("reference") or "")
    meta = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}
    plan = data.get("plan") if isinstance(data.get("plan"), dict) else {}
    customer = data.get("customer") or {}
    kind = kind_for_plan(plan.get("plan_code")) or meta.get("kind")
    if not reference or kind not in ("monthly", "yearly", "restores"):
        return "ignored"
    if int(data.get("amount") or 0) < price_of(kind):  # never trust an underpaid amount
        log.warning("underpaid %s: %s", reference, data.get("amount"))
        return "ignored"

    user = None
    if meta.get("user_id"):
        user = db.scalar(select(User).where(User.id == _uuid(meta["user_id"])))
    if user is None and customer.get("customer_code"):
        user = db.scalar(select(User).where(User.paystack_customer_code == customer["customer_code"]))
    if user is None and customer.get("email"):
        user = db.scalar(select(User).where(User.email == str(customer["email"]).lower()))
    if user is None:
        log.warning("payment %s has no matching user", reference)
        return "ignored"

    db.add(Payment(user_id=user.id, reference=reference, kind=kind, amount=int(data["amount"]), currency="NGN"))
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        return "duplicate"
    if customer.get("customer_code"):
        user.paystack_customer_code = customer["customer_code"]
    if kind == "restores":
        user.extra_restores = (user.extra_restores or 0) + get_settings().restore_pack_size
    else:
        now = utcnow()
        current = user.pro_until if user.pro_until and _aware(user.pro_until) > now else now
        user.pro_until = _aware(current) + PERIOD[kind]
        user.pro_interval = kind
        user.subscription_status = "active"
    db.commit()
    return "applied"


def _aware(d: datetime) -> datetime:
    return d if d.tzinfo else d.replace(tzinfo=timezone.utc)


def _uuid(v):
    import uuid

    try:
        return uuid.UUID(str(v))
    except ValueError:
        return None


# ---------------- Endpoints ----------------


@router.get("/billing")
def billing_status(user: CurrentUser):
    s = get_settings()
    return {
        "enabled": s.payments_enabled,
        "plan": user.plan,
        "pro_until": user.pro_until.isoformat() if user.pro_until else None,
        "interval": user.pro_interval,
        "subscription_status": user.subscription_status,
        "can_manage": bool(user.paystack_subscription_code),
        "extra_restores": user.extra_restores or 0,
        "prices": {"monthly": s.price_monthly_kobo // 100, "yearly": s.price_yearly_kobo // 100,
                   "restores": s.price_restore_pack_kobo // 100, "restore_pack_size": s.restore_pack_size},
    }


class CheckoutIn(BaseModel):
    kind: str


@router.post("/billing/checkout")
def checkout(body: CheckoutIn, user: CurrentUser):
    s = get_settings()
    if not s.payments_enabled:
        raise HTTPException(404, "Payments aren't set up yet.")
    if body.kind not in ("monthly", "yearly", "restores"):
        raise HTTPException(422, "Unknown purchase.")
    if body.kind != "restores" and user.subscription_status == "active" and user.plan == "pro" and user.paystack_subscription_code:
        raise HTTPException(409, "You already have Pro.")
    payload = {
        "email": user.email,
        "amount": price_of(body.kind),
        "currency": "NGN",
        "callback_url": f"{s.public_url.rstrip('/')}/upgrade",
        "metadata": {"user_id": str(user.id), "kind": body.kind},
    }
    if body.kind != "restores":  # a plan turns the payment into an automatic subscription
        payload["plan"] = s.paystack_plan_monthly if body.kind == "monthly" else s.paystack_plan_yearly
    try:
        data = paystack("POST", "/transaction/initialize", payload)
    except PaystackError as e:
        raise HTTPException(502, f"Couldn't start the payment: {e}")
    return {"url": data["authorization_url"]}


@router.get("/billing/verify")
def verify(reference: str, user: CurrentUser, db: DB):
    """Called when Paystack sends the user back, so Pro starts at once without waiting for the webhook."""
    if not get_settings().payments_enabled:
        raise HTTPException(404, "Payments aren't set up yet.")
    try:
        data = paystack("GET", f"/transaction/verify/{requests.utils.quote(reference, safe='')}")
    except PaystackError as e:
        raise HTTPException(502, f"Couldn't check the payment: {e}")
    meta = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}
    if meta.get("user_id") != str(user.id):
        raise HTTPException(404, "Payment not found.")
    result = apply_charge(db, data)
    db.refresh(user)
    return {"result": result, "status": data.get("status"), "plan": user.plan, "extra_restores": user.extra_restores}


@router.post("/billing/manage")
def manage(user: CurrentUser):
    """A Paystack page where the user can update their card or cancel."""
    if not user.paystack_subscription_code:
        raise HTTPException(404, "No subscription to manage.")
    try:
        data = paystack("GET", f"/subscription/{user.paystack_subscription_code}/manage/link")
    except PaystackError as e:
        raise HTTPException(502, f"Couldn't open subscription settings: {e}")
    return {"url": data["link"]}


@router.post("/webhooks/paystack")
async def webhook(request: Request, db: DB):
    s = get_settings()
    raw = await request.body()
    expected = hmac.new(s.paystack_secret_key.encode(), raw, hashlib.sha512).hexdigest()
    if not s.paystack_secret_key or not hmac.compare_digest(expected, request.headers.get("x-paystack-signature", "")):
        raise HTTPException(401, "Bad signature")
    try:
        event = json.loads(raw)
    except ValueError:
        raise HTTPException(400, "Bad JSON")
    kind, data = event.get("event"), event.get("data") or {}

    if kind == "charge.success":
        return {"result": apply_charge(db, data)}

    if kind in ("subscription.create", "subscription.not_renew", "subscription.disable"):
        customer = data.get("customer") or {}
        user = db.scalar(select(User).where(User.paystack_customer_code == customer.get("customer_code"))) \
            if customer.get("customer_code") else None
        if user is None and customer.get("email"):
            user = db.scalar(select(User).where(User.email == str(customer["email"]).lower()))
        if user is None:
            return {"result": "ignored"}
        user.paystack_customer_code = customer.get("customer_code") or user.paystack_customer_code
        if kind == "subscription.create":
            user.paystack_subscription_code = data.get("subscription_code")
            user.paystack_email_token = data.get("email_token")
            user.subscription_status = "active"
        elif kind == "subscription.not_renew":
            user.subscription_status = "non-renewing"  # Pro continues until pro_until, then ends
        else:
            user.subscription_status = "cancelled"
        db.commit()
        return {"result": "updated"}

    return {"result": "ignored"}  # other events (invoices etc.) need no action
