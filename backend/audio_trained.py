"""Frozen wav2vec2 XLS-R audio scorer with the ASVspoof 2019 LA head.

Features: layer 6 hidden states of facebook/wav2vec2-xls-r-300m (pinned
revision), mean and std over time, from 4 s clips prepared exactly as in
training: scripts/audio_asvspoof.py prep_clip and pool_layers are called
here, not copied. Head: logistic regression fitted on LA train, chosen on
LA dev; see models/audio_w2v2_head.cfg.json for provenance and results.

A file is cut into 4 s windows, up to MAX_WINDOWS spread evenly across
it, and near-silent windows are skipped. The file score is the sigmoid of
the mean window logit, as the video model averages frame decision values.
The head has only been tested on ASVspoof read speech; its error rates on
body-cam or phone audio are unknown.

The first head flagged most real speech once it was MP3-encoded (ASVspoof
audio is uncompressed). The current head was refit with an MP3 copy of
every training utterance (docs/audio-codec-protocol.md): in the codec check
it flags 4/30 real MP3 clips, against 1/30 as WAV and 3/30 as AAC. A codec
listed in UNRELIABLE_CODECS is marked unreliable, so scoring keeps it out of
the headline; none is listed now.
"""
from __future__ import annotations

import hashlib
import json
import sys
import tempfile
from pathlib import Path

import numpy as np
from scipy.io import wavfile

from . import audio as audio_mod
from . import ingest as ingest_mod

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
from audio_asvspoof import CROP, SR, pool_layers, prep_clip  # noqa: E402

HEAD = ROOT / "models" / "audio_w2v2_head.npz"
CFG = ROOT / "models" / "audio_w2v2_head.cfg.json"
MAX_WINDOWS = 16
BATCH = 4
SILENCE_STD = 1e-3  # raw waveform std on a -1..1 scale; below this a window is treated as silence
_cache: dict = {}
UNRELIABLE_CODECS: dict[str, str] = {}  # codec name (ffprobe) -> reason shown in the report


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _load():
    if "m" in _cache:
        return _cache["m"]
    import torch
    from transformers import AutoModel
    cfg = json.loads(CFG.read_text())
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    dt = torch.float16 if dev == "cuda" else torch.float32
    model = AutoModel.from_pretrained(cfg["backbone"], revision=cfg["backbone_revision"],
                                      torch_dtype=dt).to(dev).eval()
    head = np.load(HEAD)
    _cache["m"] = (model, cfg, head["w"], head["mu"], head["sd"], dev, dt)
    return _cache["m"]


def info() -> dict:
    cfg = json.loads(CFG.read_text())
    return {"name": "w2v2-asvspoof-head", "backbone": f"{cfg['backbone']} (frozen)",
            "backbone_revision": cfg["backbone_revision"], "layers": cfg["layer_ids"],
            "head_sha256": _sha(HEAD), "fitted_on": cfg["fitted_on"],
            "val_threshold": None, "calibration": "logistic_head_asvspoof_train"}


def read_audio(path: Path) -> np.ndarray:
    """Mono 16 kHz float32 on a -1..1 scale, decoded with ffmpeg."""
    with tempfile.TemporaryDirectory() as tmp:
        rate, data = wavfile.read(audio_mod._to_wav(path, Path(tmp)))
    assert rate == SR, rate
    if data.ndim > 1:
        data = data.mean(axis=1)
    if data.dtype == np.int16:
        return data.astype(np.float32) / 32768.0
    return data.astype(np.float32)


def windows(x: np.ndarray) -> tuple[list[tuple[float, np.ndarray]], int]:
    """(start_seconds, samples) for up to MAX_WINDOWS evenly spread 4 s
    windows, and how many were skipped as silent. A file shorter than one
    window is a single window, tiled by prep_clip as in training."""
    n = len(x) // CROP
    if n == 0:
        starts = [0] if len(x) else []
    else:
        starts = sorted(set(np.linspace(0, n - 1, min(n, MAX_WINDOWS)).round().astype(int).tolist()))
    out, silent = [], 0
    for i in starts:
        w = x[i * CROP:(i + 1) * CROP]
        if w.std() < SILENCE_STD:
            silent += 1
        else:
            out.append((i * CROP / SR, w))
    return out, silent


def score_clips(clips: list[np.ndarray]) -> np.ndarray:
    """Head logits for raw 16 kHz clips."""
    import torch
    model, cfg, w, mu, sd, dev, dt = _load()
    feats = []
    with torch.no_grad():
        for i in range(0, len(clips), BATCH):
            x = torch.from_numpy(np.stack([prep_clip(c) for c in clips[i:i + BATCH]]))
            hs = model(x.to(dev).to(dt), output_hidden_states=True).hidden_states
            # Training features were stored as float16; round the same way.
            pooled = pool_layers(hs, cfg["layer_ids"])
            feats.append(pooled.cpu().numpy().astype(np.float16).astype(np.float32))
    return ((np.concatenate(feats) - mu) / sd) @ w[:-1] + w[-1]


def _sigmoid(z):
    return 1 / (1 + np.exp(-np.clip(z, -30, 30)))


def analyze_audio_trained(path: Path, audit) -> dict:
    x = read_audio(path)
    wins, silent = windows(x)
    coverage = {"duration_seconds": round(len(x) / SR, 2), "windows_scored": len(wins),
                "windows_skipped_silent": silent, "seconds_scored": len(wins) * CROP // SR}
    m = info()
    codec = ingest_mod.probe(path).get("audio_codec")
    if codec in UNRELIABLE_CODECS:
        m["unreliable"] = UNRELIABLE_CODECS[codec]
    if not wins:
        audit.record("audio_analysis", model_version=m["name"], **coverage)
        return {"module": "audio_w2v2", "segments": [], "model": m, "coverage": coverage,
                "note": "no audio above the silence level; the audio model could not score this file"}
    z = score_clips([w for _, w in wins])
    probs = _sigmoid(z)
    segs = [{"segment_seconds": [round(t, 2), round(t + CROP / SR, 2)], "anomaly_score": round(float(p), 4),
             "anomaly_types": ["model_flags_voice_as_synthetic"] if p >= 0.5 else []}
            for (t, _), p in zip(wins, probs)]
    score = float(_sigmoid(z.mean()))
    audit.record("audio_analysis", model_version=m["name"], head_sha256=m["head_sha256"],
                 backbone_revision=m["backbone_revision"], audio_score=round(score, 4),
                 source_audio_codec=codec, unreliable=m.get("unreliable"), **coverage)
    return {"module": "audio_w2v2", "segments": segs, "audio_score": score, "model": m,
            "coverage": coverage}
