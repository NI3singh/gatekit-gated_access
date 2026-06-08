"""Verification adapters — the swappable "what must the user do?" piece.

If a platform changes its rules, you change the adapter, not the engine.
"""
from __future__ import annotations

import httpx

from .base import Identity, Session, VerificationAdapter

GITHUB_API = "https://api.github.com"


class ManualVerificationAdapter(VerificationAdapter):
    """Demo adapter. 'Satisfied' is whatever the simulated action set on the
    session — no network calls, so the flow is fully runnable offline."""

    name = "manual"

    def __init__(self, action_label: str = "Complete the demo action"):
        self.action_label = action_label

    async def is_satisfied(self, identity: Identity, session: Session) -> bool:
        return session.action_done

    def describe(self) -> str:
        return self.action_label


class GithubStarVerificationAdapter(VerificationAdapter):
    """True when the authenticated user has starred ``owner/repo``."""

    name = "github_star"

    def __init__(self, repo: str):
        if not repo or "/" not in repo:
            raise ValueError("github_star verify.repo must be 'owner/name'.")
        self.repo = repo

    async def is_satisfied(self, identity: Identity, session: Session) -> bool:
        if not identity.token:
            return False
        headers = {
            "Authorization": f"Bearer {identity.token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(f"{GITHUB_API}/user/starred/{self.repo}", headers=headers)
        # 204 => starred, 404 => not starred.
        return resp.status_code == 204

    def describe(self) -> str:
        return f"Star the repository {self.repo} on GitHub"


class GithubFollowVerificationAdapter(VerificationAdapter):
    """True when the authenticated user follows ``username``."""

    name = "github_follow"

    def __init__(self, username: str):
        if not username:
            raise ValueError("github_follow verify.username is required.")
        self.username = username.lstrip("@")

    async def is_satisfied(self, identity: Identity, session: Session) -> bool:
        if not identity.token:
            return False
        headers = {
            "Authorization": f"Bearer {identity.token}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.get(
                f"{GITHUB_API}/user/following/{self.username}", headers=headers
            )
        return resp.status_code == 204

    def describe(self) -> str:
        return f"Follow @{self.username} on GitHub"
