"""Confidence scoring (Week 6).

File-level score = mean of module scores. A module score is either the
trained model's file-level score (video_score / audio_score) or, for
heuristic modules, the mean of per-segment anomaly scores.

Calibration status is stated per module. A trained score is Platt scaled
on validation data only (`platt_scaled_val_only`); heuristic scores stay
`uncalibrated_poc_score`. Nothing here is validated on independent
footage, so none of it is a courtroom-grade probability.

Decision bands (documented, not tuned on test data):
  * score >= 0.5             -> "flagged_at_fixed_0.5"
  * val_threshold <= s < 0.5 -> "inconclusive" (the validation-chosen
                                 threshold flags it, the fixed 0.5 does not)
  * score < val_threshold    -> "not_flagged"
"""
from __future__ import annotations


def _mean(segments: list[dict]) -> float | None:
    if not segments:
        return None
    return sum(s["anomaly_score"] for s in segments) / len(segments)


def _module_score(result: dict) -> tuple[float | None, str]:
    for key in ("video_score", "audio_score"):
        if result.get(key) is not None:
            return float(result[key]), result.get("model", {}).get(
                "calibration", "platt_scaled_val_only")
    return _mean(result["segments"]), "uncalibrated_poc_score"


def _band(score: float, val_thr: float | None) -> str:
    if score >= 0.5:
        return "flagged_at_fixed_0.5"
    if val_thr is not None and score >= val_thr:
        return "inconclusive"
    return "not_flagged"


def score(video: dict, audio: dict) -> dict:
    parts, statuses = [], []
    for name, result in (("video", video), ("audio", audio)):
        s, status = _module_score(result)
        if s is not None:
            parts.append((name, s)); statuses.append(status)
    overall = sum(s for _, s in parts) / len(parts) if parts else None
    top_segments = []
    for module, result in (("video", video), ("audio", audio)):
        for seg in sorted(result["segments"],
                          key=lambda s: s["anomaly_score"], reverse=True)[:3]:
            top_segments.append({"module": module, **seg})
    top_segments.sort(key=lambda s: s["anomaly_score"], reverse=True)
    thrs = [r.get("model", {}).get("val_threshold") for r in (video, audio)
            if r.get("model", {}).get("val_threshold") is not None]
    val_thr = min(thrs) if thrs else None
    all_platt = bool(statuses) and all(s.startswith("platt") for s in statuses)
    return {
        "overall_score": round(overall, 4) if overall is not None else None,
        "breakdown": {name: round(s, 4) for name, s in parts},
        "module_calibration": dict(zip([n for n, _ in parts], statuses)),
        "calibration_status": "platt_scaled_val_only" if all_platt else "uncalibrated_poc_score",
        "calibration_note": ("Platt scaling was fitted on validation data only and has not been "
                             "validated on independent footage. Not a probability of fakeness."
                             if all_platt else
                             "At least one module is an uncalibrated heuristic score. Not a probability."),
        "decision_band": _band(overall, val_thr) if overall is not None else "no_score",
        "val_threshold_used_for_band": val_thr,
        "top_segments": top_segments[:5],
    }
