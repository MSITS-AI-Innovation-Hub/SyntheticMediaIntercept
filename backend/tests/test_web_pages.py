"""Pages and background analyses of the web service (backend/web.py, backend/ui.py).

analyze() is replaced by a stand-in that writes a real audit log and report.json
the way the pipeline does, so no ffmpeg or models are needed.
"""
import json
import sys
import time
from pathlib import Path

import pytest

# backend.web is imported from the repo root, like the baselines.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

pytest.importorskip("fastapi")
pytest.importorskip("httpx")  # needed by fastapi.testclient

from fastapi.testclient import TestClient  # noqa: E402

from backend import ingest, ui, web  # noqa: E402

EVENTS = ("ingest", "working_copy_created", "video_analysis", "audio_analysis", "report_generated")


@pytest.fixture
def svc(monkeypatch, tmp_path):
    state = {"user": "tester"}

    def analyze(path, context, reports_root):
        if context.get("notes") == "fail":
            raise RuntimeError("decoder failed")
        out = Path(reports_root) / ingest.sha256_of(path)[:12]
        log = ingest.AuditLog(out / "audit.jsonl")
        for e in EVENTS:
            log.record(e, sha256="ab" * 32)
        report = {"file": {"filename": "clip.mp4", "sha256": "ab" * 32},
                  "confidence": {"decision_band": "flagged_at_fixed_0.5", "overall_score": 0.91},
                  "examination": {"5.1_general": {"case_identifier": context.get("case_id", "NOT_PROVIDED"),
                                                  "report_date_utc": "2026-11-26T10:00:00Z"}}}
        (out / "report.json").write_text(json.dumps(report))
        return {"files": {"report_json": str(out / "report.json")}}

    monkeypatch.setattr(web, "analyze", analyze)
    monkeypatch.setattr(web, "REPORTS", tmp_path)
    monkeypatch.setattr(web, "DEMO", False)
    monkeypatch.setattr(web, "ORIGIN_SECRET", "")
    monkeypatch.setattr(web, "_user_from", lambda request: state["user"])
    return TestClient(web.app, follow_redirects=False), state, tmp_path


def wait(client, url):
    for _ in range(100):
        s = client.get(url).json()
        if s["state"] != "running":
            return s
        time.sleep(0.05)
    raise AssertionError("job did not finish")


def test_async_upload_reports_each_recorded_step(svc):
    client, _, _ = svc
    r = client.post("/analyze?mode=async", files={"media": ("clip.mp4", b"video bytes")}, data={"case_id": "C-1"})
    assert r.status_code == 202
    s = wait(client, r.json()["status_url"])
    assert s["state"] == "done"
    assert s["steps"] == ["hashed", "working_copy", "video", "audio", "report"]
    assert s["report_url"].startswith("/report/")


def test_async_failure_is_reported_and_upload_removed(svc):
    client, _, reports = svc
    r = client.post("/analyze?mode=async", files={"media": ("clip.mp4", b"x")}, data={"notes": "fail"})
    s = wait(client, r.json()["status_url"])
    assert s["state"] == "failed" and "decoder failed" in s["error"]
    assert not list(reports.glob("_upload_*"))


def test_jobs_are_private_to_their_user(svc):
    client, state, _ = svc
    url = client.post("/analyze?mode=async", files={"media": ("clip.mp4", b"y")}).json()["status_url"]
    wait(client, url)
    state["user"] = "someone-else"
    assert client.get(url).status_code == 404
    state["user"] = None
    assert client.get(url).status_code == 401


def test_sync_upload_still_redirects_to_the_report(svc):
    client, _, _ = svc
    r = client.post("/analyze", files={"media": ("clip.mp4", b"z")})
    assert r.status_code == 303 and r.headers["location"].startswith("/report/")


def test_reports_list_and_search(svc):
    client, _, _ = svc
    for i, case in enumerate(("ALPHA-1", "<script>x</script>")):
        wait(client, client.post("/analyze?mode=async", files={"media": ("c.mp4", f"v{i}".encode())},
                                 data={"case_id": case}).json()["status_url"])
    page = client.get("/reports").text
    assert "ALPHA-1" in page and "Flagged" in page and "0.910" in page
    assert "<script>x</script>" not in page and "&lt;script&gt;x&lt;/script&gt;" in page
    filtered = client.get("/reports", params={"q": "alpha"}).text
    assert "ALPHA-1" in filtered and "&lt;script&gt;" not in filtered


def test_audit_page_is_readable_and_raw_log_is_kept(svc):
    client, _, _ = svc
    rid = client.post("/analyze", files={"media": ("clip.mp4", b"w")}).headers["location"].rsplit("/", 1)[1]
    page = client.get(f"/report/{rid}/audit").text
    assert "File received and SHA-256 fingerprint recorded" in page and "Chain of custody" in page
    raw = client.get(f"/report/{rid}/audit.jsonl").text
    assert [json.loads(line)["event"] for line in raw.splitlines()] == list(EVENTS)


def test_upload_page_and_script(svc):
    client, _, _ = svc
    page = client.get("/").text
    assert "id='dropzone'" in page and "Chain of custody" in page and "/static/app.js" in page
    js = client.get("/static/app.js")
    assert js.status_code == 200 and js.headers["content-type"].startswith("text/javascript")
    assert "mode=async" in js.text


def test_theme_script_toggle_and_copy_buttons(svc):
    client, state, _ = svc
    rid = client.post("/analyze", files={"media": ("clip.mp4", b"w")}).headers["location"].rsplit("/", 1)[1]
    for page in (client.get("/").text, client.get(f"/report/{rid}").text):
        assert "/static/theme.js" in page and "Skip to content" in page
    assert "data-theme-toggle" in client.get("/").text
    report = client.get(f"/report/{rid}").text
    assert "data-copy=" in report and "data-print" in report
    js = client.get("/static/theme.js")
    assert js.status_code == 200 and "dt-theme" in js.text
    for name in ("other.js", "..%2Fweb.py"):
        assert client.get(f"/static/{name}").status_code == 404
    state["user"] = None
    assert "data-theme-toggle" in client.get("/").text  # sign-in page has it too


def test_signed_out_pages_show_sign_in(svc):
    client, state, _ = svc
    state["user"] = None
    assert "Sign in" in client.get("/").text and "Sign in" in client.get("/reports").text


def test_compare_two_reports_and_picker(svc):
    client, state, _ = svc
    rids = [client.post("/analyze", files={"media": (f"c{i}.mp4", f"v{i}".encode())},
                        data={"case_id": f"CASE-{i}"}).headers["location"].rsplit("/", 1)[1] for i in range(2)]
    page = client.get("/compare", params={"r": rids}).text
    assert "What changed" in page and "CASE-0" in page and "CASE-1" in page
    assert f"href='/report/{rids[0]}'" in page and f"href='/report/{rids[1]}'" in page
    assert "(+0.000)" in page and "(same file)" in page  # the stub gives every file the same hash and score
    # One id, a made-up id or a path: only the picker, nothing read from outside the reports folder.
    for bad in ([rids[0]], [rids[0], "0" * 12], [rids[0], "../web.py"]):
        page = client.get("/compare", params={"r": bad}).text
        assert "What changed" not in page and "Choose a report" in page
    assert f"<option value='{rids[0]}' selected>" in client.get("/compare", params={"r": [rids[0]]}).text
    state["user"] = None
    assert "Sign in" in client.get("/compare", params={"r": rids}).text


def test_about_is_open_and_charts_the_measured_rates(svc):
    client, state, _ = svc
    state["user"] = None
    page = client.get("/about").text
    assert "About DeepTrace" in page and "How often it is wrong" in page and "href='/'>Sign in</a>" in page
    # Rates come from the frozen and post-freeze summaries, not from text typed into the page.
    assert "Face · Celeb-DF v2, a source it never saw" in page and "70%" in page
    assert "Voice v2.1 · phone and VoIP codecs (ASVspoof 2021 LA)" in page and "19%" in page
    assert "Voice v2.1 · other corpora and codecs (ASVspoof 2021 DF)" in page and "16%" in page
    assert "Show as a table" in page
    state["user"] = "tester"
    assert "Signed in as" in client.get("/about").text


def test_compare_drops_the_reports_pointer_to_tables_it_does_not_show():
    rep = {"file": {"filename": "a.mp4", "sha256": "ab" * 32},
           "confidence": {"decision_band": "flagged_at_fixed_0.5", "overall_score": 0.9, "headline_modules": ["video"]},
           "validation_summary": {"post_freeze": {"video_robustness_fixed_0_5": {"x": {}}}}}
    from backend import report_html
    assert "See the known error rates below." in report_html._field_conditions_note(rep)
    side = ui._side(rep, "0123456789ab", "First")
    assert "Heavy compression" in side and "See the known error rates below." not in side


def test_job_status_reports_what_the_audit_log_recorded():
    events = [{"event": "ingest", "sha256": "ab" * 32, "size_bytes": 10, "has_video": True, "has_audio": False,
               "duration_seconds": 3.1},
              {"event": "working_copy_created", "matches_original": True},
              {"event": "video_fallback", "model": "cnn"},
              {"event": "video_analysis", "frames_scored": 8, "video_score": 0.0035},
              {"event": "audio_analysis", "segments_analyzed": 0, "model_version": "audio-baseline-0.1"}]
    f = web._facts(events)
    assert f["sha256"] == "ab" * 32 and f["has_video"] and not f["has_audio"] and f["duration_seconds"] == 3.1
    assert f["working_copy_ok"] is True and f["video"] == {"score": 0.0035, "frames": 8}
    assert "audio" not in f  # a heuristic score is not shown as a model score


def test_progress_panel_and_report_script(svc):
    client, _, _ = svc
    assert "id='facts'" in client.get("/").text and "id='elapsed'" in client.get("/").text
    rid = client.post("/analyze", files={"media": ("clip.mp4", b"w")}).headers["location"].rsplit("/", 1)[1]
    assert "/static/report.js" in client.get(f"/report/{rid}").text
    js = client.get("/static/report.js")
    assert js.status_code == 200 and "Frame viewer" in js.text


def test_dashboard_hero_and_sign_in_story(svc):
    client, state, _ = svc
    page = client.get("/").text
    assert "class='dash-hero'" in page and "Check video and audio evidence for AI manipulation" in page
    state["user"] = None
    page = client.get("/").text
    assert "class='login-split'" in page and "Known error rates" in page and "action='/login'" in page
