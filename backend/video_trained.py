"""Trained face-crop video detector (Week 6 wiring).

Uses the same preprocessing as training (scripts/deeptrace_face.py YuNet
crops, scripts/dt_common.py eval_prep) and a timm EfficientNet fine-tuned
in scripts/train_mixed.py. The file-level score is Platt scaling applied
to the mean per-frame logit, fitted on pooled validation videos only.

Status of the score: Platt-scaled on validation data. It has NOT been
validated on independent footage, so it is reported as
`platt_scaled_val_only`, never as a courtroom-grade probability.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

from deeptrace_face import FaceCropper  # noqa: E402
from dt_common import eval_prep  # noqa: E402

DEFAULT_MODEL = ROOT / "models" / "mixed_b3v2.pt"
# The frames per video the model was validated on (scripts/run_effnet_benchmark.py); the known error
# rates in the report only apply if the service scores the same number.
N_FRAMES = 8
_cache: dict = {}


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _load(model_path: Path):
    key = str(model_path)
    if key in _cache:
        return _cache[key]
    import timm
    import torch
    cfg = json.loads(model_path.with_suffix(".cfg.json").read_text())
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    model = timm.create_model(cfg["arch"], pretrained=False, num_classes=1)
    state = torch.load(model_path, map_location="cpu")
    state = state.get("model", state) if isinstance(state, dict) else state
    model.load_state_dict(state)
    model.to(dev).eval()
    _cache[key] = (model, cfg, dev, FaceCropper(), _sha(model_path))
    return _cache[key]


def model_info(model_path: Path = DEFAULT_MODEL) -> dict:
    cfg = json.loads(model_path.with_suffix(".cfg.json").read_text())
    return {"name": model_path.stem, "arch": cfg["arch"], "weights_sha256": _sha(model_path),
            "val_threshold": cfg.get("threshold_val_fpr10"),
            "fitted_on": cfg.get("fitted_on")}


def analyze_video_trained(path: Path, audit, model_path: Path = DEFAULT_MODEL) -> dict:
    import torch
    model, cfg, dev, cropper, wsha = _load(model_path)
    cap = cv2.VideoCapture(str(path))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    fps = cap.get(cv2.CAP_PROP_FPS) or 0.0
    if total <= 0:
        cap.release()
        return {"module": "video_trained", "segments": [], "note": "no readable video frames"}
    idxs = np.linspace(0, total - 1, N_FRAMES).astype(int)
    crops, times = [], []
    for idx in idxs:
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(idx))
        ok, frame = cap.read()
        if not ok:
            continue
        c = cropper._crop(frame)
        if c is not None:
            crops.append(c)
            times.append(idx / fps if fps else float(len(times)))
    cap.release()
    if not crops:
        audit.record("video_analysis", model_version=model_path.stem, faces_found=0)
        return {"module": "video_trained", "segments": [],
                "note": "no face detected; the trained detector cannot score this video"}
    x = torch.from_numpy(np.stack([eval_prep(c) for c in crops])).to(dev)
    with torch.no_grad():
        logits = model(x).squeeze(1).float().cpu().numpy()
    probs = 1 / (1 + np.exp(-(cfg["coef"] * logits + cfg["intercept"])))
    mean_logit = float(logits.mean())
    video_score = float(1 / (1 + np.exp(-(cfg["coef"] * mean_logit + cfg["intercept"]))))
    segments = []
    for t, p in zip(times, probs):
        segments.append({"segment_seconds": [round(t, 2), round(t + 0.04, 2)],
                         "anomaly_score": round(float(p), 4),
                         "anomaly_types": ["model_flags_face_as_synthetic"] if p >= 0.5 else []})
    audit.record("video_analysis", model_version=model_path.stem, weights_sha256=wsha,
                 frames_scored=len(segments), faces_found=len(crops), video_score=round(video_score, 4),
                 preprocessing="YuNet crop margin 1.3, 256->center 92.5% ->224, ImageNet norm")
    return {"module": "video_trained", "segments": segments, "video_score": video_score,
            "model": {"name": model_path.stem, "weights_sha256": wsha, "arch": cfg["arch"],
                      "val_threshold": cfg.get("threshold_val_fpr10"),
                      "calibration": "platt_scaled_val_only"}}
