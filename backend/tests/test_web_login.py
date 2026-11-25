"""Sign-in rate limiting and username privacy (backend/web.py /login)."""
import json
import sys
from pathlib import Path

import pytest

# backend.web is imported from the repo root, like the baselines.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

pytest.importorskip("fastapi")
pytest.importorskip("httpx")  # needed by fastapi.testclient

from fastapi.testclient import TestClient  # noqa: E402

from backend import web  # noqa: E402

SECRET = "origin-secret"


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("DEEPTRACE_SESSION_SECRET", "test-secret")
    monkeypatch.setenv("DEEPTRACE_USERS", json.dumps({"tester": web.hash_password("right", 1000)}))
    monkeypatch.setattr(web, "REPORTS", tmp_path)
    monkeypatch.setattr(web, "_fails", {})
    monkeypatch.setattr(web, "ORIGIN_SECRET", "")
    return TestClient(web.app, follow_redirects=False)


def attempt(client, forwarded=None, cloudfront=False, user="tester", password="wrong"):
    headers = {}
    if forwarded:
        headers["X-Forwarded-For"] = forwarded
    if cloudfront:
        headers["X-Origin-Verify"] = SECRET
    return client.post("/login", data={"username": user, "password": password}, headers=headers)


def test_viewers_behind_cloudfront_are_limited_separately(client, monkeypatch):
    monkeypatch.setattr(web, "ORIGIN_SECRET", SECRET)
    for _ in range(5):
        assert attempt(client, "198.51.100.7", cloudfront=True).status_code == 200
    assert attempt(client, "198.51.100.7", cloudfront=True).status_code == 429
    # Another viewer arriving through the same CloudFront edge can still sign in.
    assert attempt(client, "203.0.113.9", cloudfront=True, password="right").status_code == 303


def test_client_supplied_forwarded_entries_are_ignored(client, monkeypatch):
    monkeypatch.setattr(web, "ORIGIN_SECRET", SECRET)
    for i in range(5):
        attempt(client, f"10.0.0.{i}, 198.51.100.7", cloudfront=True)
    assert attempt(client, "10.9.9.9, 198.51.100.7", cloudfront=True).status_code == 429


def test_forwarded_header_is_not_trusted_without_cloudfront(client):
    for i in range(5):
        attempt(client, f"198.51.100.{i}")
    assert attempt(client, "198.51.100.200").status_code == 429


def test_unknown_users_cost_the_same_as_known_ones(client, monkeypatch):
    checked = []
    real_check = web._check_pw
    monkeypatch.setattr(web, "_check_pw", lambda pw, stored: checked.append(stored) or real_check(pw, stored))
    attempt(client, user="nobody")
    assert checked[0].startswith("pbkdf2$310000$")
