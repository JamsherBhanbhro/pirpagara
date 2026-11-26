import os

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from .config import settings
from .db import Base, engine
from . import models  # noqa: F401
from .routers_admin import dash, router as admin_router
from .routers_auth import router as auth_router
from .routers_complaints import router as complaints_router
from .routers_content import router as content_router
from .routers_org import router as org_router
from .routers_public import router as public_router

app = FastAPI(title="Pir Pagara Portal API", docs_url="/api/docs", openapi_url="/api/openapi.json")
if settings.auto_create_tables:
    Base.metadata.create_all(engine)

CSP = ("default-src 'self'; img-src 'self' data: https:; media-src 'self' https:; frame-src 'self' https:; "
       "object-src 'self'; style-src 'self'; script-src 'self'; base-uri 'none'; form-action 'self'; frame-ancestors 'self'")


@app.middleware("http")
async def headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("Referrer-Policy", "same-origin")
    resp.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    if not request.url.path.startswith("/api/docs"):
        resp.headers.setdefault("Content-Security-Policy", CSP)
    if settings.cookie_secure:
        resp.headers.setdefault("Strict-Transport-Security", "max-age=31536000; includeSubDomains")
    if request.url.path.startswith("/api/") and not request.url.path.startswith("/api/public/") and "/download" not in request.url.path:
        resp.headers["Cache-Control"] = "no-store"
    return resp


for r in (auth_router, public_router, content_router, org_router, complaints_router, admin_router, dash):
    app.include_router(r)


@app.get("/api/health")
def health():
    return {"ok": True}


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):  # log without sensitive data, never leak internals
    import logging
    logging.getLogger("pirpagara").exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse({"detail": "Internal server error"}, status_code=500)


STATIC = os.path.join(os.path.dirname(os.path.dirname(__file__)), "static")
if os.path.isdir(STATIC):
    app.mount("/static", StaticFiles(directory=STATIC), name="static")

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(os.path.join(STATIC, "index.html"))
