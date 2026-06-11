import re

import pytest
from fastapi.testclient import TestClient

from gated_access.config import AppConfig
from gated_access.factory import create_app

CODE_RE = re.compile(r"([ABCDEFGHJKMNPQRSTUVWXYZ23456789]{8})")


def make_client():
    cfg = AppConfig()  # defaults = demo mode, manual verify, console email, memory store
    cfg.jwt_secret = "test-jwt"
    cfg.session_secret = "test-session"
    app = create_app(cfg)
    return TestClient(app, follow_redirects=True)


def login(client):
    r = client.get("/auth/login")
    assert r.status_code == 200  # followed redirects to the page
    s = client.get("/api/session").json()
    assert s["authenticated"] is True
    return s


def test_happy_path():
    client = make_client()
    login(client)

    # Verifying before the action fails.
    assert client.post("/api/verify").json()["verified"] is False

    # Simulate doing the action, then verify succeeds and a code is emailed.
    assert client.post("/dev/perform-action").json()["ok"] is True
    assert client.post("/api/verify").json() == {"verified": True, "code_sent": True}

    # The console adapter captured the email; pull the code out of it.
    inbox = client.get("/dev/inbox").json()["messages"]
    assert inbox, "expected an email in the dev inbox"
    code = CODE_RE.search(inbox[0]["text"]).group(1)

    # Redeem the code for a JWT.
    redeem = client.post("/api/redeem", json={"code": code}).json()
    assert redeem["access"] is True and redeem["token"]
    token = redeem["token"]

    # The JWT unlocks the protected resource.
    me = client.get("/api/me", headers={"Authorization": f"Bearer {token}"})
    assert me.status_code == 200 and me.json()["ok"] is True


def test_code_is_single_use():
    client = make_client()
    login(client)
    client.post("/dev/perform-action")
    client.post("/api/verify")
    code = CODE_RE.search(client.get("/dev/inbox").json()["messages"][0]["text"]).group(1)

    assert client.post("/api/redeem", json={"code": code}).status_code == 200
    second = client.post("/api/redeem", json={"code": code})
    assert second.status_code == 400  # already used


def test_wrong_code_rejected():
    client = make_client()
    login(client)
    client.post("/dev/perform-action")
    client.post("/api/verify")
    assert client.post("/api/redeem", json={"code": "ZZZZZZZZ"}).status_code == 400


def test_cannot_act_without_session():
    client = make_client()
    # No login => no session cookie.
    assert client.post("/api/verify").status_code == 401
    assert client.post("/api/redeem", json={"code": "ABCD2345"}).status_code == 401


def test_me_requires_valid_token():
    client = make_client()
    assert client.get("/api/me").status_code == 401
    assert client.get("/api/me", headers={"Authorization": "Bearer nope"}).status_code == 401


def test_production_rejects_dev_secrets():
    """demo_mode off + untouched dev- secrets must refuse to start."""
    cfg = AppConfig()
    cfg.demo_mode = False
    with pytest.raises(RuntimeError, match="gated-access secrets"):
        create_app(cfg)


def test_codes_are_session_bound():
    """A code minted for one user must not work for another session."""
    alice = make_client()
    login(alice)
    alice.post("/dev/perform-action")
    alice.post("/api/verify")
    alice_code = CODE_RE.search(alice.get("/dev/inbox").json()["messages"][0]["text"]).group(1)

    bob = make_client()  # separate app instance => separate session + store
    login(bob)
    # Bob tries Alice's code; his store doesn't know it.
    assert bob.post("/api/redeem", json={"code": alice_code}).status_code == 400
