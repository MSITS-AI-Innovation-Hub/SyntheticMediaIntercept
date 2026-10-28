"""Audio analysis baseline (Week 4).

PoC baseline only, not a trained vocoder / voice-synthesis detector.
Any input audio is converted with ffmpeg to 16 kHz mono WAV, then split
into one-second segments. Each segment gets a small mel-spectrogram and
four interpretable signals:

- spectral flatness (noise-like vs tonal content),
- high-frequency energy share,
- spectral variability (over-smoothed vocoder output tends to vary less),
- frame-to-frame spectral change (abrupt synthesis joins).

As with video, scores are deterministic heuristics on fixed scales, not
calibrated probabilities. The interface (per-segment findings, model
version) is the contract; a trained ASVspoof-style model replaces the
internals in Week 5 refinement.
"""
from __future__ import annotations

import subprocess
import tempfile
from pathlib import Path

import numpy as np
from scipy.io import wavfile

SAMPLE_RATE = 16000


def _clip(x: float) -> float:
    return float(min(1.0, max(0.0, x)))


def _mel_filterbank(n_mels: int = 40, n_fft: int = 512) -> np.ndarray:
    def hz_to_mel(hz):
        return 2595 * np.log10(1 + hz / 700)

    def mel_to_hz(mel):
        return 700 * (10 ** (mel / 2595) - 1)

    freqs = np.fft.rfftfreq(n_fft, 1 / SAMPLE_RATE)
    mel_points = np.linspace(hz_to_mel(0), hz_to_mel(SAMPLE_RATE // 2), n_mels + 2)
    hz_points = mel_to_hz(mel_points)
    bins = np.floor((n_fft + 1) * hz_points / SAMPLE_RATE).astype(int)
    filters = np.zeros((n_mels, len(freqs)))
    for m in range(1, n_mels + 1):
        lo, center, hi = bins[m - 1], bins[m], bins[m + 1]
        for k in range(lo, center):
            filters[m - 1, k] = (k - lo) / max(1, center - lo)
        for k in range(center, hi):
            filters[m - 1, k] = (hi - k) / max(1, hi - center)
    return filters


def _to_wav(path: Path, tmpdir: Path) -> Path:
    out = tmpdir / "audio.wav"
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-i", str(path), "-vn",
         "-ac", "1", "-ar", str(SAMPLE_RATE), str(out)],
        check=True, timeout=120,
    )
    return out


def analyze_audio(path: Path, audit) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        try:
            wav_path = _to_wav(path, Path(tmp))
            rate, data = wavfile.read(wav_path)
        except Exception as exc:
            return {"module": "audio_baseline", "segments": [],
                    "note": f"no decodable audio stream ({exc})"}
        if data.ndim > 1:
            data = data.mean(axis=1)
        audio = data.astype(float)
        audio = audio / (np.abs(audio).max() or 1.0)
        filters = _mel_filterbank()
        n_fft, hop = 512, 256
        window = np.hanning(n_fft)
        segments, prev_spec = [], None
        for start in range(0, len(audio) - SAMPLE_RATE + 1, SAMPLE_RATE):
            seg = audio[start:start + SAMPLE_RATE]
            specs = []
            for i in range(0, len(seg) - n_fft + 1, hop):
                frame = seg[i:i + n_fft] * window
                mag = np.abs(np.fft.rfft(frame, n_fft))
                specs.append(filters @ mag)
            if not specs:
                continue
            spec = np.asarray(specs)  # frames x mels
            mean_spec = spec.mean(axis=0) + 1e-9
            flatness = float(np.exp(np.log(mean_spec).mean()) / mean_spec.mean())
            total = mean_spec.sum()
            high_freq = float(mean_spec[28:].sum() / total) if total else 0.0
            variability = _clip(float(spec.std(axis=0).mean() / (mean_spec.mean() or 1.0)))
            change = 0.0
            if prev_spec is not None:
                change = _clip(float(np.abs(spec.mean(axis=0) - prev_spec).mean()
                                     / (mean_spec.mean() or 1.0)))
            prev_spec = spec.mean(axis=0)
            score = _clip(0.30 * flatness + 0.25 * high_freq
                          + 0.25 * (1.0 - variability) + 0.20 * change)
            flags = []
            if flatness > 0.5:
                flags.append("noise_like_spectrum")
            if high_freq > 0.35:
                flags.append("elevated_high_frequency_energy")
            if variability < 0.3:
                flags.append("over_smoothed_spectrum")
            if change > 0.6:
                flags.append("abrupt_spectral_change")
            sec = start // SAMPLE_RATE
            segments.append({"segment_seconds": [sec, sec + 1],
                             "anomaly_score": round(score, 4),
                             "features": {"spectral_flatness": round(flatness, 4),
                                          "high_frequency_share": round(high_freq, 4),
                                          "spectral_variability": round(variability, 4),
                                          "spectral_change": round(change, 4)},
                             "anomaly_types": flags})
    audit.record("audio_analysis", segments_analyzed=len(segments),
                 model_version="audio-baseline-0.1")
    return {"module": "audio_baseline", "segments": segments}
