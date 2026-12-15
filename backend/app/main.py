"""The planx web server: the JSON API under /api, plus the built React app for every other path."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import auth, billing, goals, google, reminders, today
from .config import get_settings
from .keys import ensure_vapid_keys

settings = get_settings()
if settings.is_production and settings.secret_key.startswith("dev-only"):
    raise RuntimeError("Set PLANX_SECRET_KEY to a long random value before running in production.")



@asynccontextmanager
async def lifespan(_app):
    ensure_vapid_keys()
    yield


app = FastAPI(
    title="planx API",
    lifespan=lifespan,
    # Hide the interactive API docs in production; they're handy locally at /api/docs.
    docs_url=None if settings.is_production else "/api/docs",
    redoc_url=None,
    openapi_url=None if settings.is_production else "/api/openapi.json",
)

UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src 'self' https://fonts.gstatic.com; connect-src 'self'; frame-ancestors 'none'; "
        "base-uri 'self'; form-action 'self'"
    ),
}


@app.middleware("http")
async def protect(request: Request, call_next):
    # CSRF guard: a write request coming from a browser must come from one of our own sites.
    # Browsers always send Origin on cross-site POSTs, and attackers can't fake it.
    if request.method in UNSAFE_METHODS and request.url.path.startswith("/api/"):
        origin = request.headers.get("origin")
        if origin and origin.rstrip("/") not in settings.origins:
            return JSONResponse({"detail": "Request blocked: unknown origin"}, status_code=403)
    response = await call_next(request)
    for k, v in SECURITY_HEADERS.items():
        response.headers.setdefault(k, v)
    if settings.is_production:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


app.include_router(auth.router)
app.include_router(goals.router)
app.include_router(today.router)
app.include_router(google.router)
app.include_router(reminders.router)
app.include_router(billing.router)


@app.get("/api/health")
def health():
    return {"ok": True}


# ---- Serve the React app (after `npm run build`) ----
dist = Path(settings.frontend_dist).resolve()
if (dist / "index.html").exists():
    if (dist / "assets").exists():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            return JSONResponse({"detail": "Not found"}, status_code=404)
        file = (dist / path).resolve()
        if path and file.is_file() and dist in file.parents:
            # The service worker must never be cached, or app updates get stuck.
            headers = {"Cache-Control": "no-cache"} if file.name in {"sw.js", "index.html"} else None
            return FileResponse(file, headers=headers)
        return FileResponse(dist / "index.html", headers={"Cache-Control": "no-cache"})
