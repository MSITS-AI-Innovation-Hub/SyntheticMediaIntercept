"""The guest link behind the Showcase QR code (backend/web.py /guest/<code>)."""
import json
import sys
import time
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

pytest.importorskip("fastapi")
pytest.importorskip("httpx")  # needed by fastapi.testclient

from fastapi.testclient import TestClient  # noqa: E402

from backend import ui, web  # noqa: E402

CODE = "a" * 24


def _iso(ts: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(ts))


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("DEEPTRACE_SESSION_SECRET", "test-secret")
    monkeypatch.setenv("DEEPTRACE_USERS", json.dumps({"tester": web.hash_password("right", 1000)}))
    monkeypatch.setenv("DEEPTRACE_GUEST_CODE", CODE)
    monkeypatch.setenv("DEEPTRACE_GUEST_UNTIL", _iso(time.time() + 3600))
    monkeypatch.setattr(web, "REPORTS", tmp_path)
    monkeypatch.setattr(web, "_fails", {})
    monkeypatch.setattr(web, "_guest_runs", {})
    monkeypatch.setattr(web, "ORIGIN_SECRET", "")
    monkeypatch.setattr(web, "SECURE", False)
    return TestClient(web.app, follow_redirects=False)


def test_guest_link_signs_in_as_guest_until_it_expires(client):
    r = client.get(f"/guest/{CODE}")
    assert r.status_code == 200 and "url=/" in r.text
    cookie = r.cookies.get("dt_session")
    assert cookie and cookie.startswith("guest|")
    expires = int(cookie.split("|")[1])
    assert expires <= web._guest_until() + 1
    home = client.get("/", cookies={"dt_session": cookie})
    assert "signed in as a guest" in home.text and "Sign in</h1>" not in home.text


def test_wrong_code_is_refused_and_rate_limited(client):
    for _ in range(5):
        r = client.get("/guest/" + "b" * 24)
        assert r.status_code == 200 and "not valid or has expired" in r.text and "dt_session" not in r.cookies
    assert client.get(f"/guest/{CODE}").status_code == 429


def test_expired_link_is_refused(client, monkeypatch):
    monkeypatch.setenv("DEEPTRACE_GUEST_UNTIL", _iso(time.time() - 60))
    r = client.get(f"/guest/{CODE}")
    assert "not valid or has expired" in r.text and "dt_session" not in r.cookies


@pytest.mark.parametrize("code,until", [("", "2099-01-01T00:00:00Z"), ("short", "2099-01-01T00:00:00Z"),
                                        (CODE, ""), (CODE, "not a date")])
def test_no_guest_link_without_a_long_code_and_an_expiry(client, monkeypatch, code, until):
    monkeypatch.setenv("DEEPTRACE_GUEST_CODE", code)
    monkeypatch.setenv("DEEPTRACE_GUEST_UNTIL", until)
    assert web._guest_until() is None
    assert "dt_session" not in client.get(f"/guest/{code or 'x'}").cookies


def test_guests_get_a_few_analyses_an_hour(client, monkeypatch):
    monkeypatch.setattr(web, "GUEST_RUNS", 2)
    monkeypatch.setattr(web, "_analyze_one", lambda path, ctx: (_ for _ in ()).throw(RuntimeError("stop")))
    cookie = client.get(f"/guest/{CODE}").cookies["dt_session"]
    codes = []
    for _ in range(3):
        try:
            r = client.post("/analyze", files={"media": ("a.wav", b"x")}, cookies={"dt_session": cookie})
            codes.append(r.status_code)
        except RuntimeError:
            codes.append("analysed")
    assert codes == ["analysed", "analysed", 429]


def test_demo_clips_show_each_demo_case_once():
    rows = [{"rid": "aaaaaaaaaaaa", "file": "02-fake-face.mp4", "case": "DEMO-02", "band": "flagged_at_fixed_0.5",
             "score": 0.998, "sha": "", "date": "2"},
            {"rid": "bbbbbbbbbbbb", "file": "02-fake-face.mp4", "case": "DEMO-02", "band": "flagged_at_fixed_0.5",
             "score": 0.998, "sha": "", "date": "1"},
            {"rid": "cccccccccccc", "file": "05-real-voice.wav", "case": "DEMO-05", "band": "not_flagged",
             "score": 0.025, "sha": "", "date": "1"},
            {"rid": "dddddddddddd", "file": "mine.mp4", "case": "CASE-9", "band": "not_flagged", "score": 0.1,
             "sha": "", "date": "1"}]
    html = ui.demo_clips(rows)
    assert html.count("class='clip ") == 2 and "Fake face" in html and "voice" in html and "CASE-9" not in html
    assert ui.demo_clips(rows[3:]) == ""
