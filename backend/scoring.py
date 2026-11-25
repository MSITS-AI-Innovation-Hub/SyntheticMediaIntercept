"""Confidence scoring (Week 6, revised).

Each module that ran gets a score: a trained model's file-level score
(video_score / audio_score) or, for heuristic modules, the mean of
per-segment anomaly scores.

Only trained modules set the headline when any trained module scored.
The heuristics have not been shown to detect manipulation, and
averaging one with a trained score let an audio track change the
verdict on the same video. Heuristic scores stay in the breakdown and
set the headline only when no trained module scored.

Headline: with trained modules, overall_score is the highest of their
scores, since a file is suspect if either stream is. With heuristics
only, it stays the mean of the module scores, so the Week 5 baseline
benchmarks keep their meaning. Decision bands, each module judged
against its own validation threshold (documented, not tuned on test data):
  * any headline module >= 0.5                -> "flagged_at_fixed_0.5"
  * any headline module >= its val_threshold  -> "inconclusive"
  * otherwise                                 -> "not_flagged"

A trained model that is known to fail on this kind of input (its result
carries model["unreliable"], e.g. the audio model on MP3) is treated like
a heuristic: reported, kept out of the headline, and, when nothing more
reliable scored the file, never able to produce "flagged" on its own;
the band stops at "inconclusive".

Calibration status is stated per module: the video model is Platt scaled
on validation data only (`platt_scaled_val_only`), the audio model is a
logistic head fitted on ASVspoof training data
(`logistic_head_asvspoof_train`), heuristics are `uncalibrated_poc_score`.
Nothing here is validated on independent footage, so none of it is a
courtroom-grade probability.
"""
from __future__ import annotations


def _mean(segments: list[dict]) -> float | None:
    if not segments:
        return None
    return sum(s["anomaly_score"] for s in segments) / len(segments)


def _module(result: dict) -> dict | None:
    for key in ("video_score", "audio_score"):
        if result.get(key) is not None:
            model = result.get("model", {})
            return {"score": float(result[key]),
                    "kind": "unreliable" if model.get("unreliable") else "trained",
                    "note": model.get("unreliable"),
                    "calibration": model.get("calibration", "platt_scaled_val_only"),
                    "val_threshold": model.get("val_threshold")}
    score = _mean(result["segments"])
    if score is None:
        return None
    return {"score": score, "kind": "heuristic", "note": None,
            "calibration": "uncalibrated_poc_score", "val_threshold": None}


def _band(modules: list[dict]) -> str:
    if any(m["score"] >= 0.5 for m in modules):
        return "flagged_at_fixed_0.5"
    if any(m["val_threshold"] is not None and m["score"] >= m["val_threshold"] for m in modules):
        return "inconclusive"
    return "not_flagged"


def _calibration(head: dict) -> tuple[str, str]:
    statuses = {m["calibration"] for m in head.values()}
    if statuses == {"platt_scaled_val_only"}:
        return "platt_scaled_val_only", ("Platt scaling was fitted on validation data only and has not "
                                         "been validated on independent footage. Not a probability of fakeness.")
    if any(m["kind"] == "unreliable" for m in head.values()):
        return "trained_model_unreliable_for_input", (
            "No model that is reliable for this file scored it; see module_note. The result is "
            "capped at inconclusive. Not a probability.")
    if all(m["kind"] == "trained" for m in head.values()):
        return "trained_models_val_only", ("Trained model scores, each calibrated only on its own "
                                           "training or validation data (see module_calibration). Not "
                                           "validated on independent footage. Not a probability of fakeness.")
    return "uncalibrated_poc_score", ("No trained module scored this file; the result comes from an "
                                      "uncalibrated heuristic score. Not a probability.")


def score(video: dict, audio: dict) -> dict:
    modules = {}
    for name, result in (("video", video), ("audio", audio)):
        m = _module(result)
        if m is not None:
            modules[name] = m
    trained = {n: m for n, m in modules.items() if m["kind"] == "trained"}
    head = trained or modules
    top = max(head, key=lambda n: head[n]["score"]) if head else None
    if trained:
        overall = head[top]["score"]
    else:
        overall = sum(m["score"] for m in head.values()) / len(head) if head else None
    top_segments = []
    for module, result in (("video", video), ("audio", audio)):
        for seg in sorted(result["segments"],
                          key=lambda s: s["anomaly_score"], reverse=True)[:3]:
            top_segments.append({"module": module, **seg})
    top_segments.sort(key=lambda s: s["anomaly_score"], reverse=True)
    status, note = _calibration(head) if head else ("no_score", "No module produced a score.")
    if trained:
        band = _band(list(trained.values()))
    elif head:
        band = _band([{"score": overall, "val_threshold": None}])
        if band == "flagged_at_fixed_0.5" and any(m["kind"] == "unreliable" for m in head.values()):
            band = "inconclusive"
    else:
        band = "no_score"
    return {
        "overall_score": round(overall, 4) if overall is not None else None,
        "breakdown": {n: round(m["score"], 4) for n, m in modules.items()},
        "module_calibration": {n: m["calibration"] for n, m in modules.items()},
        "module_kind": {n: m["kind"] for n, m in modules.items()},
        "module_val_threshold": {n: m["val_threshold"] for n, m in modules.items()},
        "module_note": {n: m["note"] for n, m in modules.items() if m["note"]},
        "headline_modules": sorted(head),
        "excluded_from_headline": sorted(set(modules) - set(head)),
        "calibration_status": status,
        "calibration_note": note,
        "decision_band": band,
        "val_threshold_used_for_band": head[top]["val_threshold"] if top else None,
        "top_segments": top_segments[:5],
    }
