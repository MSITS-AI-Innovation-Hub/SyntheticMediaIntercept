"""The web service stays responsive while a file is being analysed.

analyze() is replaced by a stand-in that blocks until the test releases
it, so the test can ask the service for another page mid-analysis.
"""
import sys
import threading
import time
from pathlib import Path

import pytest

# backend.web is imported from the repo root, like the baselines.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

pytest.importorskip("fastapi")
pytest.importorskip("httpx")  # needed by fastapi.testclient

from fastapi.testclient import TestClient  # noqa: E402

from backend import web  # noqa: E402

RID = "0123456789ab"


def test_other_requests_are_served_during_analysis(monkeypatch, tmp_path):
    started, release = threading.Event(), threading.Event()

    def slow_analyze(path, context, reports_root):
        started.set()
        release.wait(10)
        return {"files": {"report_json": str(reports_root / RID / "report.json")}}

    monkeypatch.setattr(web, "analyze", slow_analyze)
    monkeypatch.setattr(web, "REPORTS", tmp_path)
    monkeypatch.setattr(web, "ORIGIN_SECRET", "")
    monkeypatch.setattr(web, "_user_from", lambda request: "tester")
    # The context manager keeps one event loop for every request, as uvicorn does.
    with TestClient(web.app, follow_redirects=False) as client:
        upload = threading.Thread(
            target=lambda: client.post("/analyze", files={"media": ("clip.mp4", b"x")}))
        upload.start()
        try:
            assert started.wait(10), "analysis never started"
            t0 = time.monotonic()
            r = client.get("/healthz")
            elapsed = time.monotonic() - t0
        finally:
            release.set()
            upload.join(15)
    assert r.status_code == 200
    assert elapsed < 2, f"health check waited {elapsed:.1f}s for the analysis to finish"
