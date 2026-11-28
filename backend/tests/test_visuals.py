"""Visual derivatives (backend/visuals.py), how the report shows them, and how the
service serves them."""
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
import pytest

# backend is imported from the repo root, like the baselines.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend import report_html, visuals  # noqa: E402

needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg on PATH")


class Audit:
    def __init__(self):
        self.events = []

    def record(self, event, **fields):
        self.events.append((event, fields))


@needs_ffmpeg
def test_make_writes_hashed_derivatives(tmp_path):
    clip = tmp_path / "clip.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=duration=3:size=320x240:rate=10",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=3", "-shortest", str(clip)], check=True)
    video = {"segments": [{"segment_seconds": [t, t + 1], "anomaly_score": s} for t, s in ((0, .2), (1, .6), (2, .4))]}
    audit = Audit()
    v = visuals.make(clip, {"has_video": True, "has_audio": True}, video, {"segments": []}, tmp_path, audit)
    assert [f["t"] for f in v["frames"]] == [0, 1, 2] and [f["score"] for f in v["frames"]] == [.2, .6, .4]
    for item in v["frames"] + [v["spectrogram"]]:
        data = (tmp_path / item["file"]).read_bytes()
        assert hashlib.sha256(data).hexdigest() == item["sha256"]
    assert (tmp_path / v["spectrogram"]["file"]).read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert len(v["waveform"]["peaks"]) == visuals.WAVE_BINS and 2.5 < v["waveform"]["seconds"] < 3.5
    assert audit.events[0][0] == "visuals_created" and len(audit.events[0][1]["files"]) == 4


def test_frames_are_capped_and_spread(tmp_path, monkeypatch):
    calls = []
    monkeypatch.setattr(visuals.subprocess, "run", lambda cmd, **k: calls.append(float(cmd[cmd.index("-ss") + 1])))
    visuals.frame_thumbnails(Path("x.mp4"), [(float(t), 0.1) for t in range(60)], tmp_path)
    assert len(calls) == visuals.MAX_FRAMES and calls[0] == 0.0 and calls[-1] == 59.0


def test_png_writer_produces_a_valid_image(tmp_path):
    rgb = np.zeros((3, 4, 3), np.uint8); rgb[1, 2] = (255, 0, 0)
    visuals._write_png(tmp_path / "x.png", rgb)
    data = (tmp_path / "x.png").read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n" and data[12:16] == b"IHDR"
    assert int.from_bytes(data[16:20], "big") == 4 and int.from_bytes(data[20:24], "big") == 3


def _report(visual):
    return {"file": {"filename": "clip.mp4", "sha256": "ab" * 32, "media": {"has_video": True, "has_audio": True}},
            "modules_used": ["video_clip", "audio_w2v2"], "segments": {"audio": [[0, 4, 0.9], [4, 8, 0.1]]},
            "confidence": {"decision_band": "flagged_at_fixed_0.5", "overall_score": 0.9,
                           "breakdown": {"video": 0.2, "audio": 0.9}, "headline_modules": ["audio", "video"]},
            "visuals": visual}


def test_report_shows_frames_and_audio_with_service_or_local_paths():
    v = {"frames": [{"t": 1.0, "score": 0.7, "file": "visuals/frames/f00.jpg", "sha256": "x"}],
         "waveform": {"seconds": 8.0, "peaks": [[-0.5, 0.5]] * 10},
         "spectrogram": {"file": "visuals/spectrogram.png", "sha256": "y", "seconds": 8.0, "n_mels": 40}}
    served = report_html.render_page(_report(v), rid="0123456789ab")
    assert "What the trained face model saw" in served and "What the trained voice model heard" in served
    assert "src='/report/0123456789ab/visuals/frames/f00.jpg'" in served
    assert "class='frame flag'" in served and "class='wave-win flag'" in served
    local = report_html.render_page(_report(v))
    assert "src='visuals/spectrogram.png'" in local
    assert "class='gauge flag'" in served


def test_report_without_visuals_has_no_panels():
    page = report_html.render_page(_report({}))
    assert "saw</h3>" not in page and "heard</h3>" not in page


def test_visual_route_serves_only_known_images(monkeypatch, tmp_path):
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient

    from backend import web
    rid = "0123456789ab"
    (tmp_path / rid / "visuals" / "frames").mkdir(parents=True)
    (tmp_path / rid / "report.json").write_text(json.dumps(_report({})))
    (tmp_path / rid / "visuals" / "frames" / "f00.jpg").write_bytes(b"\xff\xd8jpeg")
    (tmp_path / rid / "audit.jsonl").write_text("{}")
    monkeypatch.setattr(web, "REPORTS", tmp_path)
    monkeypatch.setattr(web, "ORIGIN_SECRET", "")
    monkeypatch.setattr(web, "_user_from", lambda request: "tester")
    client = TestClient(web.app)
    assert client.get(f"/report/{rid}/visuals/frames/f00.jpg").content == b"\xff\xd8jpeg"
    # Encoded "../" reaches this route undecoded by the client; the name check refuses it.
    for bad in ("..%2Freport.json", "frames%2F..%2F..%2Freport.json", "frames/f00.png", "spectrogram.png"):
        assert client.get(f"/report/{rid}/visuals/{bad}").status_code == 404
    monkeypatch.setattr(web, "_user_from", lambda request: None)
    assert client.get(f"/report/{rid}/visuals/frames/f00.jpg").status_code == 401


def test_segment_summary_leaves_out_a_kind_with_none():
    assert report_html._scored({"video_segments": 12, "audio_segments": 2}) == "out of 12 video segments and 2 audio segments scored"
    assert report_html._scored({"video_segments": 0, "audio_segments": 1}) == "out of 1 audio segment scored"
    assert report_html._scored({}) == "no segment was scored"


def test_report_gives_the_explorer_its_hooks():
    v = {"frames": [{"t": 1.0, "score": 0.7, "file": "visuals/frames/f00.jpg", "sha256": "x"}],
         "waveform": {"seconds": 8.0, "peaks": [[-0.5, 0.5]] * 10},
         "spectrogram": {"file": "visuals/spectrogram.png", "sha256": "y", "seconds": 8.0, "n_mels": 40}}
    page = report_html.render_page(_report(v), rid="0123456789ab")
    assert "class='frame flag' data-t='1.00' tabindex='0'" in page
    assert "class='scrub' data-seconds='8.00' data-windows='[[0, 4, 0.9], [4, 8, 0.1]]'" in page
    assert "class='scrub-read small'" in page
