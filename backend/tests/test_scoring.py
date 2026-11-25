"""File-level scoring (backend/scoring.py).

The key property: a heuristic module can never change the verdict once a
trained module has scored the file.
"""
import sys
from pathlib import Path

import pytest

# backend is imported from the repo root, like the baselines.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend import scoring  # noqa: E402

NONE = {"segments": []}


def video(score, thr=0.2968):
    return {"segments": [{"anomaly_score": score, "segment_seconds": [0, 0.04], "anomaly_types": []}],
            "video_score": score, "model": {"val_threshold": thr, "calibration": "platt_scaled_val_only"}}


def audio(score):
    return {"segments": [{"anomaly_score": score, "segment_seconds": [0, 4], "anomaly_types": []}],
            "audio_score": score, "model": {"val_threshold": None,
                                            "calibration": "logistic_head_asvspoof_train"}}


def heuristic(score):
    return {"segments": [{"anomaly_score": score, "segment_seconds": [0, 1], "anomaly_types": []}]}


@pytest.mark.parametrize("video_score, audio_score", [(0.10, 0.55), (0.10, 0.95), (0.70, 0.25), (0.70, 0.0)])
def test_heuristic_audio_never_changes_the_verdict(video_score, audio_score):
    alone = scoring.score(video(video_score), NONE)
    mixed = scoring.score(video(video_score), heuristic(audio_score))
    for key in ("overall_score", "decision_band", "calibration_status", "headline_modules"):
        assert mixed[key] == alone[key]
    assert mixed["excluded_from_headline"] == ["audio"]
    assert mixed["breakdown"]["audio"] == audio_score  # still reported


def test_trained_audio_flags_a_cloned_voice_on_real_video():
    r = scoring.score(video(0.10), audio(0.97))
    assert r["overall_score"] == 0.97
    assert r["decision_band"] == "flagged_at_fixed_0.5"
    assert r["headline_modules"] == ["audio", "video"]
    assert r["calibration_status"] == "trained_models_val_only"


def test_each_module_uses_its_own_threshold():
    # 0.35 is under 0.5 but over the video threshold: inconclusive on video alone.
    assert scoring.score(video(0.35), audio(0.02))["decision_band"] == "inconclusive"
    # The audio model has no inconclusive band, so the same score there is not flagged.
    assert scoring.score(video(0.05), audio(0.35))["decision_band"] == "not_flagged"


def test_headline_threshold_follows_the_top_module():
    r = scoring.score(video(0.10), audio(0.40))
    assert r["overall_score"] == 0.40
    assert r["val_threshold_used_for_band"] is None
    assert scoring.score(video(0.40), audio(0.10))["val_threshold_used_for_band"] == 0.2968


def test_heuristics_only_keep_the_mean_used_by_the_baseline_benchmarks():
    r = scoring.score(heuristic(0.4), heuristic(0.8))
    assert r["overall_score"] == 0.6
    assert r["decision_band"] == "flagged_at_fixed_0.5"
    assert r["calibration_status"] == "uncalibrated_poc_score"
    assert r["excluded_from_headline"] == []


def test_video_fallback_is_excluded_when_trained_audio_scored():
    r = scoring.score(heuristic(0.9), audio(0.1))
    assert r["headline_modules"] == ["audio"]
    assert r["excluded_from_headline"] == ["video"]
    assert r["decision_band"] == "not_flagged"


def test_no_module_scored():
    r = scoring.score(NONE, NONE)
    assert r["overall_score"] is None
    assert r["decision_band"] == "no_score"
    assert r["headline_modules"] == []


def unreliable_audio(score):
    a = audio(score)
    a["model"]["unreliable"] = "MP3 audio: flags most real speech"
    return a


def test_unreliable_audio_never_changes_the_verdict_on_video():
    for audio_score in (0.05, 0.95):
        r = scoring.score(video(0.10), unreliable_audio(audio_score))
        assert (r["overall_score"], r["decision_band"]) == (0.10, "not_flagged")
        assert r["excluded_from_headline"] == ["audio"]
        assert r["module_note"] == {"audio": "MP3 audio: flags most real speech"}


def test_unreliable_audio_alone_cannot_flag():
    high = scoring.score(NONE, unreliable_audio(0.95))
    assert high["decision_band"] == "inconclusive"
    assert high["calibration_status"] == "trained_model_unreliable_for_input"
    assert scoring.score(NONE, unreliable_audio(0.10))["decision_band"] == "not_flagged"
