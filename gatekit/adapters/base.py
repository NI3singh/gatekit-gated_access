"""Contracts shared by every adapter, plus the two stored record types.

The whole engine talks to these interfaces only. A new provider, store or
mail service is just a new subclass — no route or business-logic changes.
"""
from __future__ import annotations

import time
from abc import ABC, abstractmethod
from typing import Optional

from pydantic import BaseModel, Field


# --------------------------------------------------------------------------- #
# Data records
# --------------------------------------------------------------------------- #
class Identity(BaseModel):
    """A resolved end user, returned by an IdentityProvider."""

    provider: str
    external_id: str          # stable id from the provider (e.g. GitHub user id)
    username: str
    email: Optional[str] = None
    token: Optional[str] = None  # provider access token — used once, then dropped


class Session(BaseModel):
    """A signed-in user working through the gate."""

    id: str
    provider: str
    external_id: str
    username: str
    email: Optional[str] = None
    verified: bool = False
    action_done: bool = False  # demo-only: set by the simulated action
    # Provider access token, held transiently so the verification adapter can
    # run on a later request. Cleared the moment verification succeeds.
    token: Optional[str] = None
    created_at: float = Field(default_factory=time.time)


class Code(BaseModel):
    """A one-time access code emailed after the action is verified."""

    code: str
    session_id: str
    external_id: str
    email: Optional[str] = None
    used: bool = False
    created_at: float = Field(default_factory=time.time)
    expires_at: float = 0.0

    def is_valid_now(self) -> bool:
        return (not self.used) and time.time() < self.expires_at


# --------------------------------------------------------------------------- #
# Adapter interfaces
# --------------------------------------------------------------------------- #
class IdentityProvider(ABC):
    """Turns an OAuth round-trip into an :class:`Identity`."""

    name: str = "identity"

    @abstractmethod
    def authorize_url(self, state: str) -> str:
        """Where to send the browser to begin sign-in."""

    @abstractmethod
    async def exchange(self, code: str) -> Identity:
        """Exchange the returned ``code`` for a resolved identity."""


class VerificationAdapter(ABC):
    """Decides whether the required action has been performed."""

    name: str = "verification"

    @abstractmethod
    async def is_satisfied(self, identity: Identity, session: Session) -> bool:
        ...

    @abstractmethod
    def describe(self) -> str:
        """Human-readable instruction shown to the user."""


class EmailAdapter(ABC):
    """Delivers the access code to the user's inbox."""

    name: str = "email"

    @abstractmethod
    async def send(self, to: str, subject: str, html: str, text: str) -> None:
        ...


class StorageAdapter(ABC):
    """Persists sessions and codes."""

    name: str = "storage"

    @abstractmethod
    async def save_session(self, session: Session) -> None: ...

    @abstractmethod
    async def get_session(self, session_id: str) -> Optional[Session]: ...

    @abstractmethod
    async def save_code(self, code: Code) -> None: ...

    @abstractmethod
    async def get_code(self, code: str) -> Optional[Code]: ...

    @abstractmethod
    async def mark_code_used(self, code: str) -> None: ...

    async def close(self) -> None:  # optional hook
        return None
