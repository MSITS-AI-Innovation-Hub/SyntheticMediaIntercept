"""Trained audio module (backend/audio_trained.py) and its pipeline fallback.

The wav2vec2 backbone is replaced by a stand-in, so no model download is
needed. The head file and its config are the real ones in models/.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pytest

# backend is imported from the repo root, like the baselines.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend import audio_trained as at  # noqa: E402
from backend import pipeline  # noqa: E402

SR, CROP = at.SR, at.CROP


class Audit:
    def __init__(self):
        self.events = []

    def record(self, event, **fields):
        self.events.append((event, fields))
        return {}


def tone(seconds, amp=0.3):
    t = np.arange(int(seconds * SR)) / SR
    return (amp * np.sin(2 * np.pi * 220 * t)).astype(np.float32)


def test_short_file_is_one_window():
    wins, silent = at.windows(tone(1.5))
    assert [t for t, _ in wins] == [0.0] and silent == 0


def test_long_file_windows_are_capped_and_spread():
    wins, _ = at.windows(tone(200))  # 50 full windows
    starts = [t for t, _ in wins]
    assert len(starts) == at.MAX_WINDOWS
    assert starts[0] == 0.0 and starts[-1] == 49 * 4.0
    assert all(len(w) == CROP for _, w in wins)


def test_silent_windows_are_skipped():
    x = np.concatenate([tone(4), np.zeros(2 * CROP, np.float32), tone(4)])
    wins, silent = at.windows(x)
    assert [t for t, _ in wins] == [0.0, 12.0] and silent == 2
    assert at.windows(np.zeros(0, np.float32)) == ([], 0)


def test_head_config_and_registry_agree():
    cfg = json.loads(at.CFG.read_text())
    reg = json.loads((at.ROOT / "models" / "registry.json").read_text())["audio_w2v2_head"]
    assert reg["head_sha256"] == at.info()["head_sha256"]
    assert reg["backbone"].endswith("@" + cfg["backbone_revision"])
    head = np.load(at.HEAD)
    assert head["w"].shape == (2 * 1024 * len(cfg["layer_ids"]) + 1,)


def test_scores_use_the_training_head(monkeypatch):
    torch = pytest.importorskip("torch")
    cfg = json.loads(at.CFG.read_text())
    head = np.load(at.HEAD)

    class Backbone:
        """Hidden states that depend on the input, shaped like wav2vec2's."""
        def __call__(self, x, output_hidden_states):
            base = x[:, :199 * 320].reshape(len(x), 199, 320).mean(2, keepdim=True)
            hs = [base * (L + 1) + torch.linspace(0, 1, 1024) for L in range(25)]
            return type("Out", (), {"hidden_states": hs})()

    monkeypatch.setitem(at._cache, "m", (Backbone(), cfg, head["w"], head["mu"], head["sd"],
                                         "cpu", torch.float32))
    clips = [tone(4), tone(2, amp=0.8)]
    z = at.score_clips(clips)
    x = torch.from_numpy(np.stack([at.prep_clip(c) for c in clips]))
    f = at.pool_layers(Backbone()(x, True).hidden_states, cfg["layer_ids"]).numpy()
    f = f.astype(np.float16).astype(np.float32)
    expected = ((f - head["mu"]) / head["sd"]) @ head["w"][:-1] + head["w"][-1]
    np.testing.assert_allclose(z, expected, rtol=1e-5)


def test_analysis_result_and_coverage(monkeypatch):
    monkeypatch.setattr(at, "read_audio", lambda path: tone(10))
    monkeypatch.setattr(at, "score_clips", lambda clips: np.array([3.0, -3.0])[:len(clips)])
    audit = Audit()
    r = at.analyze_audio_trained(Path("x.wav"), audit)
    assert r["module"] == "audio_w2v2"
    assert r["coverage"] == {"duration_seconds": 10.0, "windows_scored": 2,
                             "windows_skipped_silent": 0, "seconds_scored": 8}
    assert [s["anomaly_types"] for s in r["segments"]] == [["model_flags_voice_as_synthetic"], []]
    assert r["audio_score"] == pytest.approx(0.5)  # mean logit 0
    assert r["model"]["backbone_revision"] == json.loads(at.CFG.read_text())["backbone_revision"]
    assert audit.events[-1][0] == "audio_analysis"


def test_silent_file_has_no_score(monkeypatch):
    monkeypatch.setattr(at, "read_audio", lambda path: np.zeros(3 * CROP, np.float32))
    r = at.analyze_audio_trained(Path("x.wav"), Audit())
    assert r["segments"] == [] and "audio_score" not in r
    assert r["coverage"]["windows_skipped_silent"] == 3


def test_pipeline_falls_back_to_heuristic_and_records_why(monkeypatch):
    def broken(path, audit):
        raise ImportError("No module named 'torch'")

    monkeypatch.setattr(at, "analyze_audio_trained", broken)
    monkeypatch.setattr(pipeline.audio_mod, "analyze_audio",
                        lambda path, audit: {"module": "audio_baseline", "segments": []})
    audit = Audit()
    assert pipeline._audio_module(Path("x.wav"), audit)["module"] == "audio_baseline"
    assert audit.events == [("audio_fallback", {"model": "w2v2",
                                                "reason": "ImportError: No module named 'torch'"})]


def test_pipeline_heuristic_only_when_asked(monkeypatch):
    monkeypatch.setenv("DEEPTRACE_AUDIO", "baseline")
    monkeypatch.setattr(at, "analyze_audio_trained", lambda path, audit: pytest.fail("model was run"))
    monkeypatch.setattr(pipeline.audio_mod, "analyze_audio",
                        lambda path, audit: {"module": "audio_baseline", "segments": []})
    assert pipeline._audio_module(Path("x.wav"), Audit())["module"] == "audio_baseline"


@pytest.mark.parametrize("codec, unreliable", [("mp3", True), ("aac", False), ("pcm_s16le", False)])
def test_listed_codecs_are_marked_unreliable(monkeypatch, codec, unreliable):
    monkeypatch.setattr(at, "UNRELIABLE_CODECS", {"mp3": "MP3 audio: test reason"})
    monkeypatch.setattr(at, "read_audio", lambda path: tone(4))
    monkeypatch.setattr(at, "score_clips", lambda clips: np.array([2.0]))
    monkeypatch.setattr(at.ingest_mod, "probe", lambda path: {"audio_codec": codec})
    audit = Audit()
    r = at.analyze_audio_trained(Path("x"), audit)
    assert ("unreliable" in r["model"]) is unreliable
    assert audit.events[-1][1]["source_audio_codec"] == codec


def test_no_codec_is_unreliable_with_the_v21_head():
    assert at.UNRELIABLE_CODECS == {}
    cfg = json.loads(at.CFG.read_text())
    assert cfg["version"] == "w2v2-head-v2.1" and cfg["layer_ids"] == [3, 6, 9]
    assert at.info()["name"] == "w2v2-head-v2.1" and at.info()["calibration"] == "logistic_head_v21"
