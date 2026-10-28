"""Video analysis baseline (Week 3).

PoC baseline only, not a trained deepfake detector. It extracts one frame
per second with ffmpeg, then measures four interpretable per-frame signals
that GAN / face-swap pipelines commonly disturb:

- high-frequency energy (GAN upsampling artefacts),
- block-boundary discontinuity (re-encoding / pasted-region edges),
- blur / loss of gradient detail,
- temporal inconsistency (frame-to-frame change that is abrupt, not smooth).

Scores are deterministic heuristic combinations of those signals, on fixed
scales documented in docs/week1-4-status.md. They are NOT calibrated
probabilities and must not be quoted as accuracy. Replacing this module
with a trained model is Week 5 refinement work; the module interface
(model name, version, per-segment findings) is what the rest of the
pipeline depends on.
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np

MAX_FRAMES = 60  # 1 fps, capped so a long file cannot stall the PoC


def _clip(x: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return float(min(hi, max(lo, x)))


def _frame_features(frame: np.ndarray, prev: np.ndarray | None) -> dict:
    gray = frame.mean(axis=2)
    gx = np.abs(np.diff(gray, axis=1)).mean()
    gy = np.abs(np.diff(gray, axis=0)).mean()
    # High-frequency proxy: second-difference energy, scaled to a 0-1 range.
    hf = float(np.abs(np.diff(gray, n=2, axis=1)).mean() / 12.0)
    # Blockiness proxy: gradient on 8 px boundaries vs interior.
    boundary = np.abs(np.diff(gray[:, 7::8], axis=1)).mean() if gray.shape[1] > 16 else 0.0
    blockiness = float(boundary / 12.0)
    # Blur proxy: low gradient magnitude.
    sharpness = float((gx + gy) / 2.0)
    blur = _clip(1.0 - sharpness / 8.0)
    temporal = 0.0
    if prev is not None:
        temporal = _clip(float(np.abs(frame - prev).mean() / 25.0))
    return {
        "high_frequency": _clip(hf),
        "blockiness": _clip(blockiness),
        "blur": blur,
        "temporal_inconsistency": temporal,
    }


def _score(features: dict) -> tuple[float, list[str]]:
    score = (0.35 * features["high_frequency"]
             + 0.25 * features["blockiness"]
             + 0.20 * features["blur"]
             + 0.20 * features["temporal_inconsistency"])
    flags = []
    if features["high_frequency"] > 0.6:
        flags.append("high_frequency_artefact")
    if features["blockiness"] > 0.6:
        flags.append("block_boundary_discontinuity")
    if features["blur"] > 0.7:
        flags.append("unnatural_smoothness_or_blur")
    if features["temporal_inconsistency"] > 0.6:
        flags.append("abrupt_temporal_change")
    return _clip(score), flags


def analyze_video(path: Path, audit) -> dict:
    """Return per-second segment findings. Empty list if no video stream."""
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-select_streams", "v:0",
         "-show_entries", "stream=width,height", "-of", "csv=p=0", str(path)],
        capture_output=True, text=True, timeout=30,
    )
    if probe.returncode != 0 or not probe.stdout.strip():
        return {"module": "video_baseline", "segments": [], "note": "no video stream"}
    width, height = (int(v) for v in probe.stdout.strip().split(",")[:2])
    # Downscale to keep the PoC fast; features are scale-relative.
    scale = min(1.0, 320 / max(width, 1))
    w, h = max(16, int(width * scale) // 2 * 2), max(16, int(height * scale) // 2 * 2)
    proc = subprocess.run(
        ["ffmpeg", "-v", "error", "-i", str(path), "-vf",
         f"fps=1,scale={w}:{h}", "-frames:v", str(MAX_FRAMES),
         "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
        capture_output=True, timeout=120,
    )
    frame_bytes = w * h * 3
    raw = proc.stdout
    segments, prev = [], None
    for i in range(len(raw) // frame_bytes):
        frame = np.frombuffer(raw, dtype=np.uint8, count=frame_bytes,
                              offset=i * frame_bytes).reshape(h, w, 3).astype(float)
        features = _frame_features(frame, prev)
        prev = frame
        score, flags = _score(features)
        segments.append({"segment_seconds": [i, i + 1], "anomaly_score": round(score, 4),
                         "features": {k: round(v, 4) for k, v in features.items()},
                         "anomaly_types": flags})
    audit.record("video_analysis", frames_analyzed=len(segments),
                 model_version="video-baseline-0.1")
    return {"module": "video_baseline", "segments": segments}
