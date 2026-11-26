# Post-freeze evaluation protocol (written 2026-11-26, before the run)

The results frozen on 2026-11-26 (`docs/benchmarks/validation_summary.json`) do not change.
This run adds **new, dated entries** that test the current models on data and conditions they
have never been tuned on. Nothing below may change a model, a threshold or a calibration.

## Models (as committed; no change)
- Video: frozen CLIP ViT-L/14 head (`models/clip_ml_head.npz`), scored by
  `scripts/run_clip_benchmark.py` exactly as for the frozen tests (8 face crops, Platt map).
- Audio: MP3-augmented wav2vec2 head (`models/audio_w2v2_head.npz`), scored by
  `scripts/run_audio_benchmark.py` through `backend/audio_trained.py`, as a report would score it.
- Fixed threshold 0.5. The video model is also reported at its validation threshold 0.297.

## Audio test sets
| ID | Data | Use |
|---|---|---|
| A1 | **In-the-Wild** (Muller et al. 2022; Hugging Face `mueller91/In-The-Wild`; CC BY-NC 4.0 per the authors' page, evaluation only, not redistributed): real and deepfake speech of public figures from the internet | every clip, scored once |
| A2 | **ASVspoof 2021 DF** eval subset (Zenodo 4835108, ODbL; keys from asvspoof.org): speech from 100+ generators passed through MP3, M4A and OGG codecs | a uniform random sample of 20,000 `eval`-subset trials, seed 0, drawn before any scoring; reported overall and per codec, source and vocoder type |
| A3 | **Field-condition audio**: a uniform random sample of 2,000 In-the-Wild clips (seed 1), each scored under four degradations | telephone band (8 kHz, 300-3400 Hz), white noise at 10 dB SNR, room echo, Opus at 16 kbit/s |

## Video test sets ("DPS-style" robustness)
The proposal planned synthesized DPS-style media. No DPS media is used; instead the existing
test sets are degraded the way body-cam, phone and CCTV footage is:

| ID | Data | Conditions |
|---|---|---|
| V1 | **RTFS-10k test split** (the same 100 real + 100 fake clips as the frozen test, rebuilt with `scripts/rtfs_fetch.py --n-test 100`) | original; 480p H.264 CRF 30; 360p H.264 CRF 38; low light with sensor noise; motion blur; 15 fps |
| V2 | **SDFVD** (development data, 53 + 53) | the same six conditions |

## Rules
1. Each test set and condition is scored once. Every result is reported, with Wilson 95%
   intervals and bootstrap AUC, including unfavourable ones.
2. Results are added to `validation_summary.json` as a new block dated 2026-11-26 and marked as
   post-freeze; no frozen figure changes (`backend/tests/test_frozen_results.py`).
3. Robustness is reported as the change from each set's "original" condition, since V1 is
   in-distribution and V2 is development data.
4. Not available and not used: Deepfake-Eval-2024 (gated; needs the team's own access request);
   unofficial copies of gated datasets; any DPS media.
