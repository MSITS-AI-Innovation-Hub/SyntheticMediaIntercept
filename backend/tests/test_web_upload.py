"""Upload handling of the web service (backend/web.py).

analyze() and the session check are stubbed, so no ffmpeg or login is needed.
These cover the checks from the upload-hardening PR (#4), ported from the
stdlib handler to FastAPI: bytes and context reach the pipeline intact, a
client filename cannot place the file outside the working directory, the size
cap holds, and nothing is left behind after a failure.
"""
import sys
from pathlib import Path

import pytest

# backend.web is imported from the repo root, like the baselines.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

pytest.importorskip("fastapi")
pytest.importorskip("httpx")  # needed by fastapi.testclient

from fastapi.testclient import TestClient  # noqa: E402

from backend import web  # noqa: E402

RID = "0123456789ab"


@pytest.fixture
def svc(monkeypatch, tmp_path):
    """The real app with analyze() stubbed. Returns (client, calls, reports_dir)."""
    calls = []
    reports = tmp_path / "reports"

    def analyze(path, context, reports_root):
        calls.append({"name": path.name, "parent": path.parent,
                      "data": path.read_bytes(), "context": context})
        if context.get("notes") == "fail":
            raise RuntimeError("decoder failed")
        return {"files": {"report_json": str(reports_root / RID / "report.json")}}

    monkeypatch.setattr(web, "analyze", analyze)
    monkeypatch.setattr(web, "REPORTS", reports)
    monkeypatch.setattr(web, "DEMO", False)
    monkeypatch.setattr(web, "ORIGIN_SECRET", "")
    monkeypatch.setattr(web, "_user_from", lambda request: "tester")
    client = TestClient(web.app, follow_redirects=False, raise_server_exceptions=False)
    return client, calls, reports


def leftovers(reports: Path) -> list[Path]:
    """Temporary upload directories that were not cleaned up."""
    return list(reports.glob("_upload_*"))


def test_upload_bytes_and_context_reach_pipeline(svc):
    client, calls, reports = svc
    data = bytes(range(256)) * 20 + b"\r\n--not-a-boundary\r\n"
    r = client.post("/analyze", files={"media": ("clip.mp4", data)},
                    data={"claimed_source": "bodycam", "notes": "café", "case_id": ""})
    assert r.status_code == 303
    assert r.headers["location"] == f"/report/{RID}"
    assert calls[0]["data"] == data
    # Empty fields are dropped, non-ASCII text survives, and the submitted name is kept as a label.
    assert calls[0]["context"] == {"claimed_source": "bodycam", "notes": "café", "submitted_filename": "clip.mp4"}
    assert leftovers(reports) == []


@pytest.mark.parametrize("filename", ["../../escaped.mp4", "/tmp/escaped.mp4",
                                      "..\\..\\escaped.mp4"])
def test_path_in_filename_stays_in_working_dir(svc, filename):
    client, calls, reports = svc
    r = client.post("/analyze", files={"media": (filename, b"x")})
    assert r.status_code == 303
    # The client name is never used, only its extension: <reports>/_upload_x/upload.mp4.
    assert calls[0]["name"] == "upload.mp4"
    assert calls[0]["parent"].parent.resolve() == reports.resolve()


def test_extension_is_case_insensitive(svc):
    client, calls, _ = svc
    assert client.post("/analyze", files={"media": ("CLIP.MP4", b"x")}).status_code == 303
    assert calls[0]["name"] == "upload.mp4"


@pytest.mark.parametrize("filename", ["x.exe", "noext", "..", "a.mp4.exe"])
def test_unsupported_extension_is_400(svc, filename):
    client, calls, reports = svc
    r = client.post("/analyze", files={"media": (filename, b"x")})
    assert r.status_code == 400
    assert calls == []
    assert leftovers(reports) == []


def test_missing_media_is_rejected(svc):
    client, calls, _ = svc
    r = client.post("/analyze", data={"notes": "no file"})
    assert r.status_code == 422
    assert calls == []


def test_upload_requires_login(svc, monkeypatch):
    client, calls, _ = svc
    monkeypatch.setattr(web, "_user_from", lambda request: None)
    assert client.post("/analyze", files={"media": ("a.mp4", b"x")}).status_code == 401
    assert calls == []


def test_oversize_is_413_and_not_analysed(svc, monkeypatch):
    client, calls, reports = svc
    monkeypatch.setattr(web, "MAX_BYTES", 100)
    assert client.post("/analyze", files={"media": ("a.mp4", b"0" * 100)}).status_code == 303
    calls.clear()
    assert client.post("/analyze", files={"media": ("a.mp4", b"0" * 101)}).status_code == 413
    assert calls == []
    assert leftovers(reports) == []


def test_analysis_error_is_500_and_cleans_up(svc):
    # Unlike the old stdlib handler, web.py has no JSON error body for this case:
    # the response is a plain 500. What is checked here is that the upload is
    # still removed.
    client, calls, reports = svc
    r = client.post("/analyze", files={"media": ("a.mp4", b"x")}, data={"notes": "fail"})
    assert r.status_code == 500
    assert len(calls) == 1
    assert leftovers(reports) == []
