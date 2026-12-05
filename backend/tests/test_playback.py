"""The playback copy (backend/playback.py), the /report/<id>/media route and the report page's player."""
import json
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend import consistency, ingest, playback, report, report_html, scoring  # noqa: E402

needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg not installed")
RID = "0123456789ab"


def _make(path: Path, *args: str) -> Path:
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args, str(path)], check=True, capture_output=True)
    return path


def _video(path: Path, codec: str) -> Path:
    return _make(path, "-f", "lavfi", "-i", "testsrc=size=160x120:rate=10:duration=1",
                 "-f", "lavfi", "-i", "sine=frequency=440:duration=1", "-c:v", codec, "-c:a", "aac", "-shortest")


def _wav(path: Path) -> Path:
    return _make(path, "-f", "lavfi", "-i", "sine=frequency=330:duration=1", "-c:a", "pcm_s16le")


def _codec(path: Path, kind: str) -> str:
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", f"{kind}:0", "-show_entries",
                          "stream=codec_name", "-of", "csv=p=0", str(path)], capture_output=True, text=True)
    return out.stdout.strip()


@needs_ffmpeg
def test_browser_playable_mp4_is_copied_byte_for_byte(tmp_path):
    work = _video(tmp_path / "upload.mp4", "libx264")
    log = ingest.AuditLog(tmp_path / "r" / "audit.jsonl")
    pb = playback.make(work, ingest.probe(work), tmp_path / "r", log)
    assert pb["converted"] is False and pb["kind"] == "video" and pb["mime"] == "video/mp4"
    assert pb["path"].read_bytes() == work.read_bytes()
    events = [json.loads(x) for x in log.path.read_text().splitlines()]
    assert events[-1]["event"] == "playback_copy_created" and events[-1]["sha256"] == ingest.sha256_of(work)


@needs_ffmpeg
def test_old_codec_is_converted_to_h264_and_marked(tmp_path):
    work = _video(tmp_path / "upload.avi", "mpeg4")
    pb = playback.make(work, ingest.probe(work), tmp_path / "r", ingest.AuditLog(tmp_path / "r" / "audit.jsonl"))
    assert pb["converted"] is True and pb["path"].name == "playback.mp4"
    assert _codec(pb["path"], "v") == "h264" and _codec(pb["path"], "a") == "aac"
    assert pb["source_sha256"] == ingest.sha256_of(work)  # made from the working copy, which is untouched


@needs_ffmpeg
def test_wav_plays_as_is_and_find_reads_it_back(tmp_path):
    work = _wav(tmp_path / "upload.wav")
    playback.make(work, ingest.probe(work), tmp_path / "r", ingest.AuditLog(tmp_path / "r" / "audit.jsonl"))
    pb = playback.find(tmp_path / "r")
    assert pb["kind"] == "audio" and pb["mime"] == "audio/wav" and pb["converted"] is False


def test_failure_is_recorded_and_leaves_nothing(tmp_path):
    work = tmp_path / "upload.avi"
    work.write_bytes(b"not a video")
    log = ingest.AuditLog(tmp_path / "r" / "audit.jsonl")
    media = {"has_video": True, "video_codec": "mpeg4"}
    assert playback.make(work, media, tmp_path / "r", log) is None
    assert json.loads(log.path.read_text().splitlines()[-1])["event"] == "playback_copy_failed"
    assert not (tmp_path / "r" / "playback").exists() and not (tmp_path / "r" / "playback.tmp").exists()


def test_find_is_none_without_a_copy(tmp_path):
    assert playback.find(tmp_path) is None
    (tmp_path / "playback").mkdir()
    (tmp_path / "report.json").write_text("{}")
    (tmp_path / "playback" / "playback.json").write_text('{"file": "../report.json", "mime": "video/mp4"}')
    assert playback.find(tmp_path) is None  # names the file only inside playback/


def _report(video_segments, audio_segments):
    media = {"has_video": True, "has_audio": True, "duration_seconds": 8.0}
    record = {"source_filename": "clip.mp4", "size_bytes": 10, "sha256": "ab" * 32, "media": media,
              "officer_context": {}, "model_versions": {}, "working_copy_sha256": "ab" * 32,
              "working_copy_matches_original": True}
    video = {"module": "video_clip", "video_score": 0.9, "model": {"name": "clip-ml-head", "val_threshold": 0.3},
             "segments": [{"segment_seconds": [a, b], "anomaly_score": s, "anomaly_types": []} for a, b, s in video_segments]}
    audio = {"module": "audio_w2v2", "segments": [{"segment_seconds": [a, b], "anomaly_score": s, "anomaly_types": []}
                                                  for a, b, s in audio_segments]}
    return report.build_report(record, video, audio, scoring.score(video, audio), consistency.check({}, media))


def test_player_shows_the_file_and_its_scores_on_one_clock():
    r = _report([(0, 1, 0.9), (4, 5, 0.1)], [(0, 4, 0.2), (4, 8, 0.6)])
    page = report_html.render_page(r, RID, playback={"url": f"/report/{RID}/media", "kind": "video",
                                                     "mime": "video/mp4", "converted": True})
    assert "id='player'" in page and f"<source src='/report/{RID}/media' type='video/mp4'>" in page
    assert "playsinline" in page and "a copy converted for browsers; the analysis used the original" in page
    assert page.count("class='pl-bar'") == 2 and "data-a='4.00' data-b='5.00'" in page
    assert "left:50.00%;width:12.50%" in page  # 4 to 5 s of an 8 s file


def test_no_player_without_a_playback_copy():
    page = report_html.render_page(_report([(0, 1, 0.9)], []), RID)
    assert "id='player'" not in page and "pl-media" not in page


# The web route: signed-in only, with byte ranges for phones.
pytest.importorskip("fastapi")
pytest.importorskip("httpx")
from fastapi.testclient import TestClient  # noqa: E402

from backend import web  # noqa: E402


@pytest.fixture
def svc(monkeypatch, tmp_path):
    state = {"user": "tester"}
    d = tmp_path / RID
    d.mkdir()
    (d / "report.json").write_text(json.dumps(_report([(0, 1, 0.9)], [(0, 4, 0.2)])))
    monkeypatch.setattr(web, "REPORTS", tmp_path)
    monkeypatch.setattr(web, "ORIGIN_SECRET", "")
    monkeypatch.setattr(web, "_user_from", lambda request: state["user"])
    return TestClient(web.app, follow_redirects=False), state, d


@needs_ffmpeg
def test_media_route_serves_ranges_to_signed_in_users_only(svc):
    client, state, d = svc
    wav = _wav(d / "upload.wav")
    playback.make(wav, ingest.probe(wav), d, ingest.AuditLog(d / "audit.jsonl"))
    r = client.get(f"/report/{RID}/media", headers={"Range": "bytes=0-99"})
    assert r.status_code == 206 and len(r.content) == 100
    assert r.headers["content-type"] == "audio/wav" and r.headers["content-range"].startswith("bytes 0-99/")
    assert "id='player'" in client.get(f"/report/{RID}").text
    state["user"] = None
    assert client.get(f"/report/{RID}/media").status_code == 401


def test_media_route_is_404_without_a_copy(svc):
    client, _, _ = svc
    assert client.get(f"/report/{RID}/media").status_code == 404
    assert "id='player'" not in client.get(f"/report/{RID}").text
    assert client.get("/report/../etc/media").status_code == 404
