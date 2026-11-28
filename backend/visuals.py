"""Visual derivatives for the report: frame thumbnails, waveform and spectrogram.

They let a reader see what the models saw and heard. Each image is a derivative
of the evidence (SWGDE 18-Q-002 section 5.6), so each is made from the
hash-verified working copy, hashed into the audit log and listed in the report.
Only ffmpeg and numpy are used. A failure here never stops an analysis.
"""
from __future__ import annotations

import hashlib
import shutil
import struct
import subprocess
import zlib
from pathlib import Path

import numpy as np

from .audio import _mel_filterbank

SR = 16000
MAX_FRAMES = 16
THUMB_WIDTH = 640  # sharp enough to enlarge in the report's frame viewer
WAVE_BINS = 600
SPEC_COLUMNS = 800
N_MELS = 40
# Spectrogram colours, quiet to loud: background, deep blue, cyan, amber, red.
STOPS = np.array([[0.0, 11, 15, 20], [0.35, 30, 58, 138], [0.6, 56, 189, 248], [0.8, 251, 191, 36],
                  [1.0, 248, 113, 113]])


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def frame_thumbnails(path: Path, scored: list[tuple[float, float]], out_dir: Path) -> list[dict]:
    """A thumbnail of the frame at each scored time (up to MAX_FRAMES, evenly spread)."""
    if len(scored) > MAX_FRAMES:
        scored = [scored[i] for i in np.linspace(0, len(scored) - 1, MAX_FRAMES).round().astype(int)]
    folder = out_dir / "visuals" / "frames"
    folder.mkdir(parents=True, exist_ok=True)
    frames = []
    for i, (t, score) in enumerate(scored):
        f = folder / f"f{i:02d}.jpg"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.3f}", "-i", str(path), "-frames:v", "1",
                        "-vf", f"scale={THUMB_WIDTH}:-2", "-q:v", "4", str(f)], check=True, timeout=60)
        if f.exists() and f.stat().st_size:
            frames.append({"t": round(float(t), 2), "score": round(float(score), 4),
                           "file": f"visuals/frames/{f.name}", "sha256": _sha(f)})
    return frames


def decode_audio(path: Path) -> np.ndarray:
    out = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-vn", "-f", "f32le", "-ac", "1",
                          "-ar", str(SR), "-"], capture_output=True, timeout=300).stdout
    return np.frombuffer(out, np.float32)


def waveform(x: np.ndarray, bins: int = WAVE_BINS) -> dict:
    """Min and max sample per bin, enough to draw the waveform's outline."""
    chunks = np.array_split(x, min(bins, len(x)))
    return {"seconds": round(len(x) / SR, 2),
            "peaks": [[round(float(c.min()), 3), round(float(c.max()), 3)] for c in chunks]}


def _colour(v: np.ndarray) -> np.ndarray:
    return np.stack([np.interp(v, STOPS[:, 0], STOPS[:, k]) for k in (1, 2, 3)], -1).astype(np.uint8)


def _write_png(path: Path, rgb: np.ndarray) -> None:
    h, w, _ = rgb.shape
    raw = b"".join(b"\x00" + rgb[y].tobytes() for y in range(h))

    def chunk(kind: bytes, data: bytes) -> bytes:
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)

    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def spectrogram(x: np.ndarray, out_dir: Path, n_fft: int = 512, hop: int = 256) -> dict | None:
    """Mel spectrogram (low frequencies at the bottom) as a PNG, 80 dB range."""
    if len(x) < n_fft:
        return None
    window = np.hanning(n_fft).astype(np.float32)
    starts = np.arange(0, len(x) - n_fft + 1, hop)
    frames = np.stack([x[s:s + n_fft] * window for s in starts])
    mel = np.abs(np.fft.rfft(frames, n_fft)) @ _mel_filterbank(N_MELS, n_fft).T
    db = 10 * np.log10(mel + 1e-10)
    v = np.clip((db - (db.max() - 80)) / 80, 0, 1) ** 1.6  # gamma: quiet parts dark, speech bright
    if len(v) > SPEC_COLUMNS:  # average neighbouring frames down to SPEC_COLUMNS columns
        v = np.stack([c.mean(0) for c in np.array_split(v, SPEC_COLUMNS)])
    f = out_dir / "visuals" / "spectrogram.png"
    f.parent.mkdir(parents=True, exist_ok=True)
    _write_png(f, _colour(np.repeat(v.T[::-1], 3, axis=0)))
    return {"file": "visuals/spectrogram.png", "sha256": _sha(f), "seconds": round(len(x) / SR, 2),
            "n_mels": N_MELS}


def make(work: Path, media: dict, video: dict, audio: dict, out_dir: Path, audit) -> dict:
    """All visuals for one analysis, written to out_dir/visuals and hashed into the audit log."""
    shutil.rmtree(out_dir / "visuals", ignore_errors=True)
    visuals: dict = {}
    if media.get("has_video") and video.get("segments"):
        frames = frame_thumbnails(work, [(s["segment_seconds"][0], s["anomaly_score"])
                                         for s in video["segments"]], out_dir)
        if frames:
            visuals["frames"] = frames
    if media.get("has_audio"):
        x = decode_audio(work)
        if len(x):
            visuals["waveform"] = waveform(x)
            spec = spectrogram(x, out_dir)
            if spec:
                visuals["spectrogram"] = spec
    files = {f["file"]: f["sha256"] for f in visuals.get("frames", [])}
    if "spectrogram" in visuals:
        files[visuals["spectrogram"]["file"]] = visuals["spectrogram"]["sha256"]
    if files:
        audit.record("visuals_created", source="working copy", files=files)
    return visuals
