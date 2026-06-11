"""Configuration: typed models + a loader that merges a YAML file with
environment variables (env always wins, which keeps secrets out of the file).
"""
from __future__ import annotations

import os
from typing import Optional

import yaml
from pydantic import BaseModel, Field


class CodeConfig(BaseModel):
    length: int = 8
    ttl_seconds: int = 900  # 15 minutes
    single_use: bool = True


class VerifyConfig(BaseModel):
    # "manual" is the demo adapter (no external calls). Real adapters:
    # "github_star" (needs repo) and "github_follow" (needs username).
    type: str = "manual"
    repo: Optional[str] = None      # "owner/name" for github_star
    username: Optional[str] = None  # "octocat" for github_follow


class EmailConfig(BaseModel):
    provider: str = "console"  # console | smtp | resend
    from_addr: str = "Gated Access <no-reply@gated-access.local>"
    # smtp
    smtp_host: Optional[str] = None
    smtp_port: int = 587
    smtp_user: Optional[str] = None
    smtp_password: Optional[str] = None
    smtp_use_tls: bool = True
    # resend
    resend_api_key: Optional[str] = None


class IdentityConfig(BaseModel):
    provider: str = "demo"  # demo | github
    client_id: Optional[str] = None
    client_secret: Optional[str] = None
    redirect_uri: str = "http://localhost:8000/auth/callback"
    scope: str = "read:user user:email"


class StorageConfig(BaseModel):
    backend: str = "memory"  # memory | sqlite
    path: str = "gated-access.db"


class BrandingConfig(BaseModel):
    product: str = "Acme App"
    title: str = "Request access"
    subtitle: str = "Complete one quick step and we'll email you an access code."
    accent: str = "#c6f24e"  # used by the demo UI


class AppConfig(BaseModel):
    base_url: str = "http://localhost:8000"
    host: str = "0.0.0.0"
    port: int = 8000
    jwt_secret: str = "dev-jwt-secret-change-me"
    session_secret: str = "dev-session-secret-change-me"
    access_ttl_seconds: int = 3600
    demo_mode: bool = True  # enables /dev endpoints + the simulated login
    redeem_max_attempts: int = 10
    redeem_window_seconds: int = 600

    identity: IdentityConfig = Field(default_factory=IdentityConfig)
    verify: VerifyConfig = Field(default_factory=VerifyConfig)
    email: EmailConfig = Field(default_factory=EmailConfig)
    storage: StorageConfig = Field(default_factory=StorageConfig)
    code: CodeConfig = Field(default_factory=CodeConfig)
    branding: BrandingConfig = Field(default_factory=BrandingConfig)


def _apply_env(cfg: AppConfig) -> AppConfig:
    """Override secret/deploy values from the environment if present."""
    env = os.environ

    if "GATED_ACCESS_BASE_URL" in env:
        cfg.base_url = env["GATED_ACCESS_BASE_URL"]
    if "GATED_ACCESS_JWT_SECRET" in env:
        cfg.jwt_secret = env["GATED_ACCESS_JWT_SECRET"]
    if "GATED_ACCESS_SESSION_SECRET" in env:
        cfg.session_secret = env["GATED_ACCESS_SESSION_SECRET"]
    if "GATED_ACCESS_DEMO_MODE" in env:
        cfg.demo_mode = env["GATED_ACCESS_DEMO_MODE"].lower() in {"1", "true", "yes"}

    # identity / github oauth
    if "GITHUB_CLIENT_ID" in env:
        cfg.identity.client_id = env["GITHUB_CLIENT_ID"]
    if "GITHUB_CLIENT_SECRET" in env:
        cfg.identity.client_secret = env["GITHUB_CLIENT_SECRET"]
    if "GITHUB_REDIRECT_URI" in env:
        cfg.identity.redirect_uri = env["GITHUB_REDIRECT_URI"]

    # email
    if "RESEND_API_KEY" in env:
        cfg.email.resend_api_key = env["RESEND_API_KEY"]
    if "SMTP_HOST" in env:
        cfg.email.smtp_host = env["SMTP_HOST"]
    if "SMTP_PORT" in env:
        cfg.email.smtp_port = int(env["SMTP_PORT"])
    if "SMTP_USER" in env:
        cfg.email.smtp_user = env["SMTP_USER"]
    if "SMTP_PASSWORD" in env:
        cfg.email.smtp_password = env["SMTP_PASSWORD"]

    return cfg


def load_config(path: Optional[str] = None) -> AppConfig:
    """Load config from a YAML file (if found) then apply env overrides.

    Lookup order for the file: the ``path`` argument, then ``$GATED_ACCESS_CONFIG``,
    then ``gated-access.yaml`` in the working directory. Missing file is fine —
    defaults give you a working demo out of the box.
    """
    path = path or os.environ.get("GATED_ACCESS_CONFIG") or "gated-access.yaml"
    data: dict = {}
    if path and os.path.exists(path):
        with open(path, "r", encoding="utf-8") as fh:
            data = yaml.safe_load(fh) or {}

    cfg = AppConfig(**data)
    return _apply_env(cfg)
