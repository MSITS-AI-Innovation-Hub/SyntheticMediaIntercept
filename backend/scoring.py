"""Confidence scoring (Week 3, extended in Week 4).

The file-level score is a weighted mean of per-segment anomaly scores,
with a per-module breakdown so the report can show *what* fed the score,
not just the number.

Calibration status is stated explicitly: with no labelled validation set
yet (that is Week 5 benchmarking), this score is an uncalibrated PoC
score. It must not be presented as "87% probability this file is fake".
Calibration curves against FaceForensics++ / ASVspoof are a Week 5
deliverable, after which this module gains a fitted calibration map.
"""
from __future__ import annotations


def _mean(segments: list[dict]) -> float | None:
    if not segments:
        return None
    return sum(s["anomaly_score"] for s in segments) / len(segments)


def score(video: dict, audio: dict) -> dict:
    video_score, audio_score = _mean(video["segments"]), _mean(audio["segments"])
    parts, weights = [], []
    if video_score is not None:
        parts.append(("video", video_score)); weights.append(1.0)
    if audio_score is not None:
        parts.append(("audio", audio_score)); weights.append(1.0)
    overall = (sum(s * w for (_, s), w in zip(parts, weights)) / sum(weights)
               if parts else None)
    top_segments = []
    for module, result in (("video", video), ("audio", audio)):
        for seg in sorted(result["segments"],
                          key=lambda s: s["anomaly_score"], reverse=True)[:3]:
            top_segments.append({"module": module, **seg})
    top_segments.sort(key=lambda s: s["anomaly_score"], reverse=True)
    return {
        "overall_score": round(overall, 4) if overall is not None else None,
        "breakdown": {name: round(score_, 4) for name, score_ in parts},
        "calibration_status": "uncalibrated_poc_score",
        "calibration_note": ("Not a probability. Calibration against labelled "
                             "test sets is Week 5 work."),
        "top_segments": top_segments[:5],
    }
