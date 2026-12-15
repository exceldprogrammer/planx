import hashlib
import hmac
import json
from datetime import timedelta

import pytest

import app.billing as billing
from app.config import get_settings
from app.db import SessionLocal
from app.models import User, utcnow

PW = "correct horse battery"
SECRET = "sk_test_abc"


@pytest.fixture()
def paystack_on(monkeypatch):
    s = get_settings()
    monkeypatch.setattr(s, "paystack_secret_key", SECRET)
    monkeypatch.setattr(s, "paystack_plan_monthly", "PLN_month")
    monkeypatch.setattr(s, "paystack_plan_yearly", "PLN_year")
    calls = []

    def fake(method, path, json_body=None):
        calls.append((method, path, json_body))
        return {"authorization_url": "https://checkout.paystack.com/xyz", "reference": "ref1"}

    monkeypatch.setattr(billing, "paystack", fake)
    return calls


def signup(client, email="ada@example.com"):
    return client.post("/api/auth/signup", json={"name": "Ada", "email": email, "password": PW}).json()


def send_webhook(client, event, secret=SECRET):
    raw = json.dumps(event).encode()
    sig = hmac.new(secret.encode(), raw, hashlib.sha512).hexdigest()
    return client.post("/api/webhooks/paystack", content=raw, headers={"x-paystack-signature": sig, "content-type": "application/json"})


def charge(user_id, kind="monthly", amount=250_000, reference="ref1", plan=None, email="ada@example.com"):
    return {"event": "charge.success", "data": {
        "status": "success", "currency": "NGN", "reference": reference, "amount": amount,
        "metadata": {"user_id": user_id, "kind": kind} if user_id else {},
        "plan": {"plan_code": plan} if plan else {},
        "customer": {"email": email, "customer_code": "CUS_1"},
    }}


def test_checkout_hidden_when_not_configured(client):
    signup(client)
    assert client.post("/api/billing/checkout", json={"kind": "monthly"}).status_code == 404


def test_checkout_uses_plan_and_server_price(client, paystack_on):
    signup(client)
    r = client.post("/api/billing/checkout", json={"kind": "yearly"})
    assert r.json()["url"].startswith("https://checkout.paystack.com")
    _, path, body = paystack_on[0]
    assert path == "/transaction/initialize" and body["plan"] == "PLN_year" and body["amount"] == 2_000_000
    client.post("/api/billing/checkout", json={"kind": "restores"})
    assert "plan" not in paystack_on[1][2]


def test_webhook_rejects_bad_signature(client, paystack_on):
    u = signup(client)
    assert send_webhook(client, charge(u["id"]), secret="wrong").status_code == 401
    assert client.get("/api/auth/me").json()["tier"] == "free"


def test_monthly_payment_gives_pro_once(client, paystack_on):
    u = signup(client)
    assert send_webhook(client, charge(u["id"])).json()["result"] == "applied"
    assert send_webhook(client, charge(u["id"])).json()["result"] == "duplicate"  # Paystack retries are safe
    assert client.get("/api/auth/me").json()["tier"] == "pro"
    with SessionLocal() as db:
        until = db.query(User).one().pro_until
    assert timedelta(days=30) < until.replace(tzinfo=None) - utcnow().replace(tzinfo=None) < timedelta(days=32)


def test_renewal_without_metadata_found_by_customer(client, paystack_on):
    u = signup(client)
    send_webhook(client, charge(u["id"], reference="first"))
    renewal = charge(None, reference="renew1", plan="PLN_month")
    assert send_webhook(client, renewal).json()["result"] == "applied"
    with SessionLocal() as db:
        until = db.query(User).one().pro_until
    assert until.replace(tzinfo=None) - utcnow().replace(tzinfo=None) > timedelta(days=61)


def test_underpaid_charge_ignored(client, paystack_on):
    u = signup(client)
    assert send_webhook(client, charge(u["id"], amount=100)).json()["result"] == "ignored"
    assert client.get("/api/auth/me").json()["tier"] == "free"


def test_restore_pack_adds_restores(client, paystack_on):
    u = signup(client)
    send_webhook(client, charge(u["id"], kind="restores", amount=50_000, reference="r1"))
    assert client.get("/api/billing").json()["extra_restores"] == 3


def test_subscription_lifecycle(client, paystack_on):
    u = signup(client)
    send_webhook(client, charge(u["id"]))
    customer = {"customer_code": "CUS_1", "email": "ada@example.com"}
    send_webhook(client, {"event": "subscription.create", "data": {"subscription_code": "SUB_1", "email_token": "tok", "customer": customer}})
    b = client.get("/api/billing").json()
    assert b["can_manage"] and b["subscription_status"] == "active"
    assert client.post("/api/billing/checkout", json={"kind": "monthly"}).status_code == 409  # no double subscription
    send_webhook(client, {"event": "subscription.not_renew", "data": {"customer": customer}})
    b = client.get("/api/billing").json()
    assert b["subscription_status"] == "non-renewing" and b["plan"] == "pro"  # keeps Pro until the period ends


def test_pro_expires(client, paystack_on):
    signup(client)
    with SessionLocal() as db:
        db.query(User).one().pro_until = utcnow() - timedelta(minutes=1)
        db.commit()
    assert client.get("/api/auth/me").json()["tier"] == "free"


def test_verify_only_own_payment(client, paystack_on, monkeypatch):
    signup(client)
    monkeypatch.setattr(billing, "paystack", lambda m, p, j=None: {**charge("someone-else")["data"]})
    assert client.get("/api/billing/verify?reference=ref1").status_code == 404
