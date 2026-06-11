"""Identity providers.

* :class:`DemoIdentityProvider` — fabricates a believable user with no
  external calls, so the full flow runs locally with zero setup.
* :class:`GithubIdentityProvider` — a real GitHub OAuth web flow.
"""
from __future__ import annotations

import secrets
import urllib.parse

import httpx

from .base import Identity, IdentityProvider

GITHUB_AUTHORIZE = "https://github.com/login/oauth/authorize"
GITHUB_TOKEN = "https://github.com/login/oauth/access_token"
GITHUB_API = "https://api.github.com"


class DemoIdentityProvider(IdentityProvider):
    name = "demo"

    def authorize_url(self, state: str) -> str:
        # The demo never leaves the app; the login route handles it directly.
        return f"/auth/callback?state={state}&demo=1"

    async def exchange(self, code: str) -> Identity:  # pragma: no cover - unused
        return self.demo_identity()

    @staticmethod
    def demo_identity() -> Identity:
        handle = "octo-" + secrets.token_hex(3)
        return Identity(
            provider="demo",
            external_id=handle,
            username=handle,
            email=f"{handle}@demo.gated-access.local",
            token="demo-token",
        )


class GithubIdentityProvider(IdentityProvider):
    name = "github"

    def __init__(self, client_id: str, client_secret: str, redirect_uri: str, scope: str):
        if not client_id or not client_secret:
            raise ValueError(
                "GitHub identity requires GITHUB_CLIENT_ID and GITHUB_CLIENT_SECRET."
            )
        self.client_id = client_id
        self.client_secret = client_secret
        self.redirect_uri = redirect_uri
        self.scope = scope

    def authorize_url(self, state: str) -> str:
        query = urllib.parse.urlencode(
            {
                "client_id": self.client_id,
                "redirect_uri": self.redirect_uri,
                "scope": self.scope,
                "state": state,
                "allow_signup": "true",
            }
        )
        return f"{GITHUB_AUTHORIZE}?{query}"

    async def exchange(self, code: str) -> Identity:
        async with httpx.AsyncClient(timeout=15) as client:
            token_resp = await client.post(
                GITHUB_TOKEN,
                headers={"Accept": "application/json"},
                data={
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "code": code,
                    "redirect_uri": self.redirect_uri,
                },
            )
            token_resp.raise_for_status()
            payload = token_resp.json()
            access_token = payload.get("access_token")
            if not access_token:
                raise ValueError(f"GitHub token exchange failed: {payload}")

            headers = {
                "Authorization": f"Bearer {access_token}",
                "Accept": "application/vnd.github+json",
                "X-GitHub-Api-Version": "2022-11-28",
            }
            user = (await client.get(f"{GITHUB_API}/user", headers=headers)).json()
            email = user.get("email")
            if not email:
                emails = (await client.get(f"{GITHUB_API}/user/emails", headers=headers)).json()
                if isinstance(emails, list):
                    primary = next(
                        (e for e in emails if e.get("primary") and e.get("verified")),
                        next((e for e in emails if e.get("verified")), None),
                    )
                    if primary:
                        email = primary.get("email")

        return Identity(
            provider="github",
            external_id=str(user["id"]),
            username=user["login"],
            email=email,
            token=access_token,
        )
