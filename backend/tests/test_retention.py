"""Reports are records: re-analysis keeps earlier reports, and the
retention purge runs only in demo mode."""
import json
import os
import shutil
import sys
import time
from pathlib import Path

import numpy as np
import pytest
from scipy.io import wavfile

# backend is imported from the repo root, like the baselines.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend import pipeline  # noqa: E402


@pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")),
                    reason="needs ffmpeg and ffprobe on PATH")
def test_reanalysis_keeps_earlier_reports(monkeypatch, tmp_path):
    monkeypatch.setenv("DEEPTRACE_AUDIO", "baseline")  # no model download needed
    wav = tmp_path / "tone.wav"
    t = np.arange(32000) / 16000
    wavfile.write(wav, 16000, (8000 * np.sin(2 * np.pi * 440 * t)).astype(np.int16))
    reports = tmp_path / "reports"

    first = pipeline.analyze(wav, {"case_id": "first"}, reports)
    out = Path(first["files"]["report_json"]).parent
    first_json = (out / "report.json").read_text()
    pipeline.analyze(wav, {"case_id": "second"}, reports)
    pipeline.analyze(wav, {"case_id": "third"}, reports)

    archived = sorted((out / "previous").iterdir())
    assert len(archived) == 2  # distinct folders even within the same second
    # The earlier report keeps the visuals it refers to (here the spectrogram of the tone).
    assert {p.name for p in archived[0].iterdir()} == {"report.json", "report.md", "report.html", "visuals"}
    assert (archived[0] / "visuals" / "spectrogram.png").exists()
    cases = sorted(json.loads((d / "report.json").read_text())["examination"]["5.1_general"]["case_identifier"]
                   for d in archived)
    assert cases == ["first", "second"]
    assert first_json in [(d / "report.json").read_text() for d in archived]
    current = json.loads((out / "report.json").read_text())
    assert current["examination"]["5.1_general"]["case_identifier"] == "third"
    events = [json.loads(line)["event"] for line in (out / "audit.jsonl").read_text().splitlines()]
    assert events.count("ingest") == 3
    assert events.count("previous_report_archived") == 2


@pytest.mark.parametrize("demo, kept", [(False, True), (True, False)])
def test_purge_only_runs_in_demo_mode(monkeypatch, tmp_path, demo, kept):
    pytest.importorskip("fastapi")
    from backend import web

    old = tmp_path / "0123456789ab"
    old.mkdir()
    (old / "report.json").write_text("{}")
    past = time.time() - 48 * 3600
    os.utime(old, (past, past))
    monkeypatch.setattr(web, "REPORTS", tmp_path)
    monkeypatch.setattr(web, "DEMO", demo)
    web._purge()
    assert old.exists() is kept
