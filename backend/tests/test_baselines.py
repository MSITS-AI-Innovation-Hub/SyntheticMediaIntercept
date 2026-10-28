import shutil
import subprocess

import pytest

from deeptrace.benchmark.runner import DETECTORS
from deeptrace.detectors import Modality
from deeptrace.detectors import baselines
from deeptrace.detectors.baselines import (
    AudioBaselineDetector,
    PipelineBaselineDetector,
    VideoBaselineDetector,
)


def seg(start, score, flags=(), **features):
    return {
        "segment_seconds": [start, start + 1],
        "anomaly_score": score,
        "features": features,
        "anomaly_types": list(flags),
    }


@pytest.fixture
def fake_backend(monkeypatch):
    """Stand-ins for the ffmpeg-backed analysers, so these tests need no ffmpeg."""
    calls = []
    state = {"media": {"has_video": True, "has_audio": True}}

    def video(path, audit):
        calls.append("video")
        return {"module": "video_baseline",
                "segments": [seg(0, 0.2), seg(1, 0.6, ["high_frequency_artefact"], blur=0.1)]}

    def audio(path, audit):
        calls.append("audio")
        return {"module": "audio_baseline",
                "segments": [seg(0, 0.8, ["noise_like_spectrum", "over_smoothed_spectrum"])]}

    monkeypatch.setattr(baselines.shutil, "which", lambda name: f"/usr/bin/{name}")
    monkeypatch.setattr(baselines.ingest_mod, "probe", lambda path: state["media"])
    monkeypatch.setattr(baselines.video_mod, "analyze_video", video)
    monkeypatch.setattr(baselines.audio_mod, "analyze_audio", audio)
    return state, calls


def test_pipeline_score_matches_backend_scoring(fake_backend, tmp_path):
    r = PipelineBaselineDetector().detect(tmp_path / "x.mp4")
    # backend/scoring.py: mean per module (video 0.4, audio 0.8), then mean of modules.
    assert r.score == pytest.approx(0.6)
    assert r.modality == Modality.AUDIOVISUAL
    assert r.calibrated is False
    assert [s.modality for s in r.segments] == [Modality.VIDEO] * 2 + [Modality.AUDIO]


def test_segment_conversion(fake_backend, tmp_path):
    r = PipelineBaselineDetector().detect(tmp_path / "x.mp4")
    first, second, third = r.segments
    assert (second.start_s, second.end_s, second.score) == (1, 2, 0.6)
    assert first.label == "none"
    assert second.label == "high_frequency_artefact"
    assert third.label == "noise_like_spectrum,over_smoothed_spectrum"
    assert "blur=0.1" in second.explanation


def test_single_modality_detectors_skip_the_other_module(fake_backend, tmp_path):
    _, calls = fake_backend
    v = VideoBaselineDetector().detect(tmp_path / "x.mp4")
    assert calls == ["video"]
    assert v.score == pytest.approx(0.4)
    calls.clear()
    a = AudioBaselineDetector().detect(tmp_path / "x.mp4")
    assert calls == ["audio"]
    assert a.score == pytest.approx(0.8)


def test_no_usable_stream_raises(fake_backend, tmp_path):
    state, calls = fake_backend
    state["media"] = {"has_video": False, "has_audio": True}
    with pytest.raises(ValueError, match="no score"):
        VideoBaselineDetector().detect(tmp_path / "x.wav")
    assert calls == []


def test_missing_ffmpeg_is_a_clear_error(monkeypatch):
    monkeypatch.setattr(baselines.shutil, "which", lambda name: None)
    with pytest.raises(RuntimeError, match="needs ffmpeg and ffprobe on PATH"):
        VideoBaselineDetector()


def test_registered_in_runner():
    for name in ("video-baseline", "audio-baseline", "pipeline-baseline"):
        assert DETECTORS[name].name == name


@pytest.mark.skipif(shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None,
                    reason="needs ffmpeg and ffprobe on PATH")
def test_audio_baseline_on_real_media(tmp_path):
    wav = tmp_path / "tone.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi",
                    "-i", "sine=frequency=440:duration=3", str(wav)], check=True)
    r = AudioBaselineDetector().detect(wav)
    assert 0 <= r.score <= 1
    assert len(r.segments) == 3
