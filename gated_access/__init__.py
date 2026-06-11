"""Gated Access — pluggable action-gated access.

Require a verifiable action (star a repo, follow a user, or your own custom
check) before granting access, then issue a one-time code and a signed
access token. Identity, verification, storage and email are all swappable
adapters, so the same engine survives a policy change — you just swap an
adapter, not the project.
"""

from ._version import __version__
from .config import AppConfig, load_config  # noqa: E402
from .factory import create_app  # noqa: E402

__all__ = ["AppConfig", "load_config", "create_app", "__version__"]
