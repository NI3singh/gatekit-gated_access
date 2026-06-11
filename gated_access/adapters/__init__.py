"""Swappable adapters: identity, verification, storage and email.

Each category is defined by a small abstract base class in ``base.py``.
Swap an implementation here and the rest of the engine is untouched —
this is what lets Gated Access survive a provider/policy change.
"""
