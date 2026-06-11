"""Tokens: random one-time codes + signed JWT access tokens."""
from __future__ import annotations

import secrets
import time
from typing import Optional

import jwt

# Unambiguous alphabet — no 0/O/1/I/L to avoid typos when reading from email.
_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"


def generate_code(length: int = 8) -> str:
    return "".join(secrets.choice(_ALPHABET) for _ in range(length))


def issue_access_token(secret: str, *, subject: str, username: str, ttl_seconds: int) -> str:
    now = int(time.time())
    payload = {
        "sub": subject,
        "username": username,
        "scope": "app:access",
        "iat": now,
        "exp": now + ttl_seconds,
        "iss": "gated-access",
    }
    return jwt.encode(payload, secret, algorithm="HS256")


def verify_access_token(secret: str, token: str) -> Optional[dict]:
    try:
        return jwt.decode(token, secret, algorithms=["HS256"], options={"require": ["exp", "sub"]})
    except jwt.PyJWTError:
        return None
