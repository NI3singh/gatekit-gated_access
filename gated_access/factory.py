"""Build adapters from config, assemble the engine, and expose the HTTP API.

The API is intentionally small and frontend-agnostic — any stack can drive it:

    GET  /auth/login            begin sign-in
    GET  /auth/callback         finish sign-in (sets a signed session cookie)
    GET  /api/session           current status (authenticated? action? verified?)
    POST /api/verify            check the action; on success email a code
    POST /api/redeem            exchange a code for a JWT access token
    GET  /api/me                example protected resource (needs the JWT)
    GET  /dev/inbox             demo-only: view captured emails
    POST /dev/perform-action    demo-only: simulate doing the action
"""
from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from .adapters.email import (
    ConsoleEmailAdapter,
    DevInbox,
    ResendEmailAdapter,
    SmtpEmailAdapter,
)
from .adapters.identity import DemoIdentityProvider, GithubIdentityProvider
from .adapters.storage import MemoryStorage, SqliteStorage
from .adapters.verification import (
    GithubFollowVerificationAdapter,
    GithubStarVerificationAdapter,
    ManualVerificationAdapter,
)
from ._version import __version__
from .config import AppConfig, load_config
from .security import COOKIE_NAME
from .service import GatedAccess, GatedAccessError
from .tokens import verify_access_token

_HERE = Path(__file__).resolve().parent


# --------------------------------------------------------------------------- #
# Adapter construction
# --------------------------------------------------------------------------- #
def _build_identity(cfg: AppConfig):
    if cfg.identity.provider == "demo":
        return DemoIdentityProvider()
    if cfg.identity.provider == "github":
        return GithubIdentityProvider(
            cfg.identity.client_id or "",
            cfg.identity.client_secret or "",
            cfg.identity.redirect_uri,
            cfg.identity.scope,
        )
    raise ValueError(f"Unknown identity provider: {cfg.identity.provider}")


def _build_verification(cfg: AppConfig):
    t = cfg.verify.type
    if t == "manual":
        repo = cfg.verify.repo or "acme/cool-project"
        return ManualVerificationAdapter(action_label=f"Star {repo} on GitHub")
    if t == "github_star":
        return GithubStarVerificationAdapter(cfg.verify.repo or "")
    if t == "github_follow":
        return GithubFollowVerificationAdapter(cfg.verify.username or "")
    raise ValueError(f"Unknown verification type: {t}")


def _build_email(cfg: AppConfig):
    p = cfg.email.provider
    if p == "console":
        return ConsoleEmailAdapter()
    if p == "smtp":
        return SmtpEmailAdapter(
            cfg.email.smtp_host, cfg.email.smtp_port, cfg.email.smtp_user,
            cfg.email.smtp_password, cfg.email.from_addr, cfg.email.smtp_use_tls,
        )
    if p == "resend":
        return ResendEmailAdapter(cfg.email.resend_api_key or "", cfg.email.from_addr)
    raise ValueError(f"Unknown email provider: {p}")


def _build_storage(cfg: AppConfig):
    if cfg.storage.backend == "memory":
        return MemoryStorage()
    if cfg.storage.backend == "sqlite":
        return SqliteStorage(cfg.storage.path)
    raise ValueError(f"Unknown storage backend: {cfg.storage.backend}")


def build_gated_access(cfg: AppConfig) -> GatedAccess:
    return GatedAccess(
        config=cfg,
        identity=_build_identity(cfg),
        verification=_build_verification(cfg),
        email=_build_email(cfg),
        storage=_build_storage(cfg),
    )


# --------------------------------------------------------------------------- #
# App + routes
# --------------------------------------------------------------------------- #
def create_app(config: Optional[AppConfig] = None) -> FastAPI:
    cfg = config or load_config()
    if not cfg.demo_mode and (
        cfg.jwt_secret.startswith("dev-") or cfg.session_secret.startswith("dev-")
    ):
        raise RuntimeError(
            "demo_mode is off but jwt_secret/session_secret are still the dev "
            "defaults. Generate real values with `gated-access secrets` and set "
            "GATED_ACCESS_JWT_SECRET / GATED_ACCESS_SESSION_SECRET in the environment."
        )
    dk = build_gated_access(cfg)
    secure_cookie = cfg.base_url.lower().startswith("https")

    app = FastAPI(title="Gated Access", version=__version__)
    app.state.gated_access = dk
    templates = Jinja2Templates(directory=str(_HERE / "templates"))
    app.mount("/static", StaticFiles(directory=str(_HERE / "static")), name="static")

    @app.exception_handler(GatedAccessError)
    async def _dk_error(_: Request, exc: GatedAccessError):
        return JSONResponse({"error": exc.message}, status_code=exc.status_code)

    async def _session(request: Request):
        raw = request.cookies.get(COOKIE_NAME)
        if not raw:
            return None
        sid = dk.cookie.unsign(raw)
        return await dk.get_session(sid) if sid else None

    def _set_cookie(resp, session_id: str):
        resp.set_cookie(
            COOKIE_NAME, dk.cookie.sign(session_id),
            httponly=True, samesite="lax", secure=secure_cookie, max_age=86400, path="/",
        )

    # ---- pages ---- #
    @app.get("/", response_class=HTMLResponse)
    async def index(request: Request):
        return templates.TemplateResponse(
            request,
            "index.html",
            {
                "branding": cfg.branding,
                "action": dk.verification.describe(),
                "demo_mode": cfg.demo_mode,
                "version": app.version,
            },
        )

    @app.get("/healthz")
    async def healthz():
        return {"ok": True, "version": app.version}

    # ---- auth ---- #
    @app.get("/auth/login")
    async def auth_login():
        url, _ = dk.begin_auth()
        return RedirectResponse(url, status_code=302)

    @app.get("/auth/callback")
    async def auth_callback(request: Request, code: str = "", state: str = "", demo: int = 0):
        session = await dk.complete_auth(code, state, demo=bool(demo))
        resp = RedirectResponse("/?step=verify", status_code=302)
        _set_cookie(resp, session.id)
        return resp

    @app.post("/auth/logout")
    async def auth_logout():
        resp = JSONResponse({"ok": True})
        resp.delete_cookie(COOKIE_NAME, path="/")
        return resp

    # ---- api ---- #
    @app.get("/api/session")
    async def api_session(request: Request):
        s = await _session(request)
        if not s:
            return {
                "authenticated": False,
                "action": dk.verification.describe(),
                "demo_mode": cfg.demo_mode,
            }
        return {
            "authenticated": True,
            "username": s.username,
            "email": s.email,
            "action": dk.verification.describe(),
            "action_done": s.action_done,
            "verified": s.verified,
            "demo_mode": cfg.demo_mode,
        }

    @app.post("/api/verify")
    async def api_verify(request: Request):
        s = await _session(request)
        if not s:
            raise GatedAccessError("No active session. Sign in first.", 401)
        ok = await dk.verify_and_issue(s.id)
        return {"verified": ok, "code_sent": ok}

    @app.post("/api/redeem")
    async def api_redeem(request: Request):
        s = await _session(request)
        if not s:
            raise GatedAccessError("No active session. Sign in first.", 401)
        body = await request.json()
        code = str(body.get("code", ""))
        client_key = f"{s.id}:{request.client.host if request.client else 'unknown'}"
        token = await dk.redeem(s.id, code, client_key)
        resp = JSONResponse({"access": True, "token": token})
        return resp

    @app.get("/api/me")
    async def api_me(request: Request):
        auth = request.headers.get("Authorization", "")
        token = auth[7:] if auth.lower().startswith("bearer ") else ""
        claims = verify_access_token(cfg.jwt_secret, token)
        if not claims:
            return JSONResponse({"error": "Invalid or missing access token."}, status_code=401)
        return {"ok": True, "username": claims.get("username"), "claims": claims}

    # ---- demo-only ---- #
    if cfg.demo_mode:
        @app.post("/dev/perform-action")
        async def dev_perform_action(request: Request):
            s = await _session(request)
            if not s:
                raise GatedAccessError("No active session.", 401)
            await dk.simulate_action(s.id)
            return {"ok": True}

        @app.get("/dev/inbox")
        async def dev_inbox():
            return {"messages": DevInbox.all()}

    return app
