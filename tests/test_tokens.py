from gated_access.tokens import (
    generate_code,
    issue_access_token,
    verify_access_token,
)

ALPHABET = set("ABCDEFGHJKMNPQRSTUVWXYZ23456789")


def test_code_length_and_alphabet():
    code = generate_code(8)
    assert len(code) == 8
    assert set(code) <= ALPHABET  # no ambiguous 0/O/1/I/L


def test_codes_are_random():
    codes = {generate_code(8) for _ in range(200)}
    assert len(codes) > 190  # overwhelmingly unique


def test_jwt_roundtrip():
    token = issue_access_token("secret", subject="42", username="octo", ttl_seconds=60)
    claims = verify_access_token("secret", token)
    assert claims and claims["sub"] == "42" and claims["username"] == "octo"


def test_jwt_rejects_wrong_secret():
    token = issue_access_token("secret", subject="42", username="octo", ttl_seconds=60)
    assert verify_access_token("other-secret", token) is None


def test_jwt_rejects_expired():
    token = issue_access_token("secret", subject="42", username="octo", ttl_seconds=-1)
    assert verify_access_token("secret", token) is None
