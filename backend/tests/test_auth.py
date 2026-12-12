from app.models import AuthSession
from app.db import SessionLocal

USER = {"name": "Ada", "email": "Ada@Example.com", "password": "correct horse battery", "timezone": "Africa/Lagos"}


def test_signup_sets_secure_cookie_and_me_works(client):
    r = client.post("/api/auth/signup", json=USER)
    assert r.status_code == 201
    assert r.json()["email"] == "ada@example.com"
    assert r.json()["timezone"] == "Africa/Lagos"
    cookie = r.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie
    me = client.get("/api/auth/me")
    assert me.status_code == 200 and me.json()["name"] == "Ada"


def test_session_token_is_stored_hashed(client):
    client.post("/api/auth/signup", json=USER)
    token = client.cookies.get("planx_session")
    with SessionLocal() as db:
        stored = db.query(AuthSession).one()
    assert stored.token_hash != token and len(stored.token_hash) == 64


def test_duplicate_email_rejected(client):
    client.post("/api/auth/signup", json=USER)
    r = client.post("/api/auth/signup", json={**USER, "email": "ada@example.com"})
    assert r.status_code == 409


def test_short_password_rejected(client):
    assert client.post("/api/auth/signup", json={**USER, "password": "short"}).status_code == 422


def test_bad_timezone_falls_back_to_utc(client):
    assert client.post("/api/auth/signup", json={**USER, "timezone": "Mars/Base"}).json()["timezone"] == "UTC"


def test_login_logout_flow(client):
    client.post("/api/auth/signup", json=USER)
    client.post("/api/auth/logout")
    assert client.get("/api/auth/me").status_code == 401
    bad = client.post("/api/auth/login", json={"email": USER["email"], "password": "wrong password!"})
    unknown = client.post("/api/auth/login", json={"email": "nobody@example.com", "password": "wrong password!"})
    assert bad.status_code == unknown.status_code == 401
    assert bad.json() == unknown.json()  # doesn't reveal which emails exist
    ok = client.post("/api/auth/login", json={"email": USER["email"], "password": USER["password"]})
    assert ok.status_code == 200
    assert client.get("/api/auth/me").status_code == 200


def test_logout_revokes_session_server_side(client):
    client.post("/api/auth/signup", json=USER)
    token = client.cookies.get("planx_session")
    client.post("/api/auth/logout")
    client.cookies.set("planx_session", token)
    assert client.get("/api/auth/me").status_code == 401


def test_login_rate_limited(client):
    client.post("/api/auth/signup", json=USER)
    codes = [
        client.post("/api/auth/login", json={"email": USER["email"], "password": "wrong password!"}).status_code
        for _ in range(11)
    ]
    assert codes[-1] == 429


def test_cross_site_post_blocked(client):
    r = client.post("/api/auth/signup", json=USER, headers={"Origin": "https://evil.example"})
    assert r.status_code == 403


def test_security_headers_present(client):
    r = client.get("/api/health")
    assert r.json() == {"ok": True}
    assert r.headers["x-frame-options"] == "DENY"
    assert "default-src 'self'" in r.headers["content-security-policy"]
