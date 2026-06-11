"""The engine. Ties the four adapters together into the access flow:

    begin_auth  ->  complete_auth  ->  verify (+ email code)  ->  redeem (-> JWT)

All business rules (state/CSRF, single-use codes, expiry, rate limiting,
token issuance) live here; routes are a thin HTTP shell over this class.
"""
from __future__ import annotations

import secrets
import time
from typing import Optional, Tuple

from .adapters.base import (
    Code,
    EmailAdapter,
    Identity,
    IdentityProvider,
    Session,
    StorageAdapter,
    VerificationAdapter,
)
from .adapters.identity import DemoIdentityProvider
from .config import AppConfig
from .security import RateLimiter, SessionCookie, StateStore
from .tokens import generate_code, issue_access_token


class GatedAccessError(Exception):
    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


class GatedAccess:
    def __init__(
        self,
        config: AppConfig,
        identity: IdentityProvider,
        verification: VerificationAdapter,
        email: EmailAdapter,
        storage: StorageAdapter,
    ):
        self.config = config
        self.identity = identity
        self.verification = verification
        self.email = email
        self.storage = storage
        self.cookie = SessionCookie(config.session_secret)
        self.state = StateStore()
        self.limiter = RateLimiter(config.redeem_max_attempts, config.redeem_window_seconds)

    # -- step 1: kick off sign-in ------------------------------------------ #
    def begin_auth(self) -> Tuple[str, str]:
        state = secrets.token_urlsafe(24)
        self.state.issue(state)
        return self.identity.authorize_url(state), state

    # -- step 2: finish sign-in, create a session ------------------------- #
    async def complete_auth(self, code: str, state: str, demo: bool = False) -> Session:
        if not self.state.consume(state):
            raise GatedAccessError("Invalid or expired sign-in state.", 400)

        if demo and self.config.demo_mode:
            identity = DemoIdentityProvider.demo_identity()
        else:
            identity = await self.identity.exchange(code)

        session = Session(
            id=secrets.token_urlsafe(24),
            provider=identity.provider,
            external_id=identity.external_id,
            username=identity.username,
            email=identity.email,
            token=identity.token,
        )
        await self.storage.save_session(session)
        return session

    # -- step 3: verify the action, email a one-time code ------------------ #
    async def verify_and_issue(self, session_id: str) -> bool:
        session = await self.storage.get_session(session_id)
        if not session:
            raise GatedAccessError("No active session. Sign in first.", 401)

        identity = Identity(
            provider=session.provider,
            external_id=session.external_id,
            username=session.username,
            email=session.email,
            token=session.token,
        )
        if not await self.verification.is_satisfied(identity, session):
            return False

        session.verified = True
        session.token = None  # provider token no longer needed — drop it
        await self.storage.save_session(session)

        if not session.email:
            raise GatedAccessError("No email address available for this account.", 400)

        code = generate_code(self.config.code.length)
        await self.storage.save_code(
            Code(
                code=code,
                session_id=session.id,
                external_id=session.external_id,
                email=session.email,
                expires_at=time.time() + self.config.code.ttl_seconds,
            )
        )
        await self._send_code_email(session.email, code)
        return True

    # -- step 4: redeem the code for an access token ----------------------- #
    async def redeem(self, session_id: str, code: str, client_key: str) -> str:
        if not self.limiter.allow(client_key):
            raise GatedAccessError("Too many attempts. Try again later.", 429)

        session = await self.storage.get_session(session_id)
        if not session:
            raise GatedAccessError("No active session. Sign in first.", 401)

        record = await self.storage.get_code((code or "").strip().upper())
        if (
            not record
            or record.session_id != session.id
            or record.external_id != session.external_id
        ):
            raise GatedAccessError("That code is not valid for this session.", 400)
        if not record.is_valid_now():
            raise GatedAccessError("That code has expired or was already used.", 400)

        if self.config.code.single_use:
            await self.storage.mark_code_used(record.code)

        return issue_access_token(
            self.config.jwt_secret,
            subject=session.external_id,
            username=session.username,
            ttl_seconds=self.config.access_ttl_seconds,
        )

    # -- demo helper: simulate performing the action ----------------------- #
    async def simulate_action(self, session_id: str) -> None:
        session = await self.storage.get_session(session_id)
        if not session:
            raise GatedAccessError("No active session.", 401)
        session.action_done = True
        await self.storage.save_session(session)

    async def get_session(self, session_id: Optional[str]) -> Optional[Session]:
        if not session_id:
            return None
        return await self.storage.get_session(session_id)

    # --------------------------------------------------------------------- #
    async def _send_code_email(self, to: str, code: str) -> None:
        product = self.config.branding.product
        subject = f"Your {product} access code"
        text = (
            f"Here is your one-time access code for {product}:\n\n"
            f"    {code}\n\n"
            f"Enter it on the access page to continue. It expires in "
            f"{self.config.code.ttl_seconds // 60} minutes and can be used once."
        )
        html = _email_html(product, code, self.config.code.ttl_seconds // 60, self.config.branding.accent)
        await self.email.send(to, subject, html, text)


def _email_html(product: str, code: str, minutes: int, accent: str) -> str:
    return f"""\
<!doctype html><html><body style="margin:0;background:#0d0f0c;padding:32px;font-family:Helvetica,Arial,sans-serif;color:#e7eae3">
  <table role="presentation" width="100%" style="max-width:460px;margin:0 auto;background:#15181300;">
    <tr><td style="padding:8px 0 24px;font-size:13px;letter-spacing:.18em;text-transform:uppercase;color:#8b9183">{product}</td></tr>
    <tr><td style="font-size:20px;font-weight:600;padding-bottom:8px">Your access code</td></tr>
    <tr><td style="font-size:14px;color:#a7ada0;padding-bottom:24px">Use this once on the access page to continue.</td></tr>
    <tr><td style="background:#191c16;border:1px solid #2a2e25;border-radius:14px;padding:22px;text-align:center">
      <div style="font-family:'Courier New',monospace;font-size:34px;font-weight:700;letter-spacing:.32em;color:{accent}">{code}</div>
    </td></tr>
    <tr><td style="font-size:12px;color:#6f7568;padding-top:18px">Expires in {minutes} minutes. If you didn't request this, ignore this email.</td></tr>
  </table>
</body></html>"""
