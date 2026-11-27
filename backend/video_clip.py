"""Frozen multi-layer CLIP ViT-L/14 face-crop scorer (Week 6).

Features: CLS token of intermediate layers (see models/clip_ml_head.cfg.json),
layer-normalised, L2-normalised per layer, concatenated. Head: logistic
regression fitted on FF++/DFD/RTFS-10k train crops. File score: Platt scaling
of the mean per-frame decision value, fitted on pooled validation videos only.
Preprocessing matches scripts/clip_features_ml.py exactly (YuNet 256 crop,
resize to 224, CLIP mean/std).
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

HEAD = ROOT / "models" / "clip_ml_head.npz"
CFG = ROOT / "models" / "clip_ml_head.cfg.json"
MEAN = np.array([0.48145466, 0.4578275, 0.40821073], np.float32)
STD = np.array([0.26862954, 0.26130258, 0.27577711], np.float32)
# The frames per video the model was validated on (scripts/run_clip_benchmark.py); the known error
# rates in the report only apply if the service scores the same number.
N_FRAMES = 8
BACKBONE = "openai/clip-vit-large-patch14"
# Pinned so a report can name the exact weights; this is the revision used in training.
BACKBONE_REVISION = "32bd64288804d66eefd0ccbe215aa642df71cc41"
_cache: dict = {}


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _prep(bgr: np.ndarray) -> np.ndarray:
    x = cv2.cvtColor(cv2.resize(bgr, (224, 224), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB)
    return ((x.astype(np.float32) / 255 - MEAN) / STD).transpose(2, 0, 1)


def _load():
    if "m" in _cache:
        return _cache["m"]
    import torch
    from transformers import CLIPModel
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    dt = torch.float16 if dev == "cuda" else torch.float32
    model = CLIPModel.from_pretrained(BACKBONE, revision=BACKBONE_REVISION, torch_dtype=dt).to(dev).eval()
    cfg = json.loads(CFG.read_text())
    head = np.load(HEAD)
    _cache["m"] = (model, cfg, head["w"], float(head["b"]), dev, dt, FaceCropper(size=256, margin=1.3))
    return _cache["m"]


def info() -> dict:
    cfg = json.loads(CFG.read_text())
    return {"name": "clip-ml-head", "backbone": f"{BACKBONE} (frozen)",
            "backbone_revision": BACKBONE_REVISION,
            "layers": cfg["layer_ids"], "head_sha256": _sha(HEAD),
            "val_threshold": cfg["threshold_val_fpr10"], "fitted_on": cfg["fitted_on"],
            "calibration": "platt_scaled_val_only"}


def score_crops(crops: list[np.ndarray]) -> tuple[np.ndarray, float]:
    """Per-crop decision values and the Platt-mapped file score."""
    import torch
    model, cfg, w, b, dev, dt, _ = _load()
    x = torch.from_numpy(np.stack([_prep(c) for c in crops])).to(dev).to(dt)
    with torch.no_grad():
        hs = model.vision_model(pixel_values=x, output_hidden_states=True).hidden_states
        blocks = [torch.nn.functional.layer_norm(hs[L][:, 0].float(), (1024,)) for L in cfg["layer_ids"]]
        blocks = [bl / bl.norm(dim=1, keepdim=True) for bl in blocks]
        f = torch.cat(blocks, 1) / np.sqrt(len(blocks))
    dec = f.cpu().numpy() @ w + b
    score = float(1 / (1 + np.exp(-(cfg["platt_coef"] * dec.mean() + cfg["platt_intercept"]))))
    return dec, score


def analyze_video_clip(path: Path, audit) -> dict:
    cfg = json.loads(CFG.read_text())
    cropper = _load()[6]
    cap = cv2.VideoCapture(str(path))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    fps = cap.get(cv2.CAP_PROP_FPS) or 0.0
    crops, times = [], []
    if total > 0:
        for idx in np.linspace(0, total - 1, N_FRAMES).astype(int):
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(idx))
            ok, frame = cap.read()
            if ok:
                c = cropper._crop(frame)
                if c is not None:
                    crops.append(c); times.append(idx / fps if fps else float(len(times)))
    cap.release()
    if not crops:
        audit.record("video_analysis", model_version="clip-ml-head", faces_found=0)
        return {"module": "video_clip", "segments": [], "note": "no face detected; cannot score this video"}
    dec, score = score_crops(crops)
    pf = 1 / (1 + np.exp(-(cfg["platt_coef"] * dec + cfg["platt_intercept"])))
    segs = [{"segment_seconds": [round(t, 2), round(t + 0.04, 2)], "anomaly_score": round(float(p), 4),
             "anomaly_types": ["model_flags_face_as_synthetic"] if p >= 0.5 else []}
            for t, p in zip(times, pf)]
    m = info()
    audit.record("video_analysis", model_version="clip-ml-head", head_sha256=m["head_sha256"],
                 frames_scored=len(segs), video_score=round(score, 4))
    return {"module": "video_clip", "segments": segs, "video_score": score, "model": m}
