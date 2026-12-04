# DeepTrace

AI-assisted deepfake detection for audio and video files, built by **Synthetic Media Intercept** (Mississippi AI Innovation Hub) for the Mississippi Department of Public Safety (DPS).

DeepTrace analyzes uploaded media for indicators of synthetic manipulation, produces a confidence assessment, flags specific anomalies, and generates a structured output report aligned with LEVA and SWGDE standards. **Note: the advisory-only framing in the original proposal was superseded at the Oct 14 DPS kickoff. Reports are now built to be courtroom-defensible trial exhibits, with a chain-of-custody audit trail. See docs/poc-revised-2026-10-14.md.**

## What it looks like

| Dashboard | Report (a real face with motion blur, wrongly flagged, and the report says so) |
|---|---|
| ![Dashboard: the seven demo clips with their results and scores](docs/screenshots/dashboard-dark.png) | ![Report: score gauge, model scores, file examined, and the clip playing with each scored frame marked under it](docs/screenshots/report-light.png) |
| **Compare**: the same speech, clean and with echo | **About**: how often it wrongly flags real files |
| ![Two reports side by side: a real face at 0.004, not flagged, next to the same face with motion blur at 0.989, flagged](docs/screenshots/compare-dark.png) | ![Bar chart of false-positive rates, on the data it was built for and away from it](docs/screenshots/about-chart-light.png) |

- **Upload** a video or audio file with its case number; the file is fingerprinted (SHA-256) on arrival and
  analysed on a hash-verified working copy. Live progress shows each step.
- **Report** in two tiers: a plain-language summary for investigators (score, result, what it means for
  this kind of file, frames or waveform and spectrogram, a timeline) and the technical detail for analysts
  (score breakdown, flagged moments, known error rates, chain of custody, SWGDE 18-Q-002 record). Print or
  save as PDF.
- **Play the file** on its report, with each model's scores marked under it on the same clock. While it
  plays, the scored frame lights up and the readout shows the score for that moment. Files browsers can't
  play are converted for viewing only; the analysis always uses the original.
- **Play the file** on its report, with each model's scores marked under it on the same clock. While it
  plays, the scored frame lights up and the readout shows the score for that moment. Files browsers can't
  play are converted for viewing only; the analysis always uses the original.
- **Compare** two reports side by side, for example a clip and a compressed or blurred copy of it.
- **Cases** list with search, an **audit log** per file, and an **About** page that is open without
  signing in.
- Light and dark themes, and layouts for phones and tablets ([a report on a phone](docs/screenshots/report-phone-dark.png)).

## Team

- **Pramish Pandey** — Backend Developer & Data Engineer (AI model integration, backend logic, audio/video processing pipeline)
- **Sameen Chand** — Frontend Developer & AI Engineer (web dashboard UI/UX, accuracy testing, LEVA/SWGDE-aligned report logic)
- **Nischit Sharma** — Full-stack development, system integration, accuracy benchmarking

## Repository layout

- `backend/` — the pipeline (`pipeline.py`, `ingest.py`, `video_clip.py`, `audio_trained.py`, `scoring.py`),
  the reports (`report.py`, `report_html.py`) and the web service (`web.py`, `ui.py`, `static/`)
- `models/` — trained heads, their configs and `registry.json` (pinned backbones, file hashes)
- `scripts/` — training, benchmarks, the summary of the later tests and the demo pack
- `deploy/` — AWS: the demo (`deploy_demo.py`) and one-off GPU/CPU jobs (`gpu_job.py`, `jobs/`)
- `docs/` — validation statement, evaluation protocols, run records (`benchmarks/`), standards notes
- `tests/` — end-to-end checks; unit tests are in `backend/tests/`
- `data/` — datasets (never commit real case media; `data/raw` is git-ignored except the placeholder)
- `reports/` — where reports are written (git-ignored; `DEEPTRACE_REPORTS` changes it)

## Quickstart

Requirements: Python 3.10+, system ffmpeg / ffprobe, and from the repo root:

```bash
pip install -e 'backend[dev]'                        # core, web service, tests
pip install torch transformers opencv-python timm    # trained models (optional)
```

Without the optional packages the pipeline still runs, on the heuristic
baselines, and every report says so.

```bash
python -m backend.cli /path/to/media.mp4

# Web service (sign-in required) at http://localhost:8000
export DEEPTRACE_USERS="{\"analyst\": \"$(python -m backend.app --hash)\"}"
export DEEPTRACE_SESSION_SECRET="$(python -c 'import secrets; print(secrets.token_hex(32))')"
export DEEPTRACE_COOKIE_SECURE=0     # local http only
python -m backend.app

(cd backend && pytest) && python tests/test_pipeline.py && python tests/test_web.py
```

Each run writes `reports/<sha256[:12]>/report.json`, `report.md` and
`report.html` (two tiers: a plain-language summary for investigators, then
the technical detail for analysts), plus `audit.jsonl` (SHA-256 at ingest,
the hash-verified working copy, every processing step and model version).
Re-analysing a file keeps the earlier report under `previous/`.

## Models and known error rates

| Stream | Model | Weights |
|---|---|---|
| Video | Pretrained CLIP ViT-L/14 (frozen, not retrained) on face crops + trained logistic head, Platt scaled | `models/clip_ml_head.npz` |
| Audio | Voice v2.1: pretrained wav2vec2 XLS-R 300M (frozen; layers 3, 6, 9) + trained logistic head, ASVspoof 2019 LA and In-the-Wild training speakers with degraded copies | `models/audio_w2v2_head.npz` |

Pretrained backbones are pinned to exact Hugging Face revisions and listed
in `models/registry.json`. If a trained model cannot run, the pipeline falls
back to the heuristic baseline and records why; heuristic scores never set
the result when a trained model scored the file.

### How accurate is it?

It depends on what the file looks like, and every report says so. The targets were at least 85%
accuracy and under 10% of real files wrongly flagged.

| Test | Accuracy | Real files wrongly flagged |
|---|---|---|
| Faces, on the kinds of video it was trained on (FaceForensics++, DFD, RTFS-10k test sets) | 93-96% | 2-9% |
| Faces, on a dataset it never saw in training (Celeb-DF v2) | 73% | 70% |
| Faces, the same test videos clean vs. heavily compressed to 360p (RTFS-10k test) | 95% vs. 67% | 7% vs. 53% |
| Voices (v2.1), phone and internet-call audio (ASVspoof 2021 LA) | catches 99.5% of fakes | 18.5% |
| Voices (v2.1), a fresh sample of voice deepfakes (ASVspoof 2021 DF) | catches 99.8% of fakes | 16.0% |
| Voices (v2.1), real GSM mobile-phone audio | | 71% |

So the face model meets the targets on the kind of video it learned from, and neither model
meets them yet on unfamiliar or degraded media. A deepfake detector that is only tested on its own kind of data looks better
than it is; we tested it on the hard cases on purpose, and the report prints these numbers next
to every result so a flag on a blurry or phone-quality file is read as weak evidence.

**Why the word "frozen" appears.** It means two things here:

- *Frozen models.* The large pretrained networks (CLIP for faces, wav2vec2 for voices) are used
  as they are, and only a small classifier on top was trained. That keeps training cheap and the
  models reproducible.
- *Frozen results.* On 2026-11-26 the test results were locked, and a test fails if anyone edits
  them. Everything measured after that date, such as the compression, blur and low-light tests
  and the voice v2.1 model, is kept in a separate file (`docs/benchmarks/post_freeze_results.json`)
  with its plan written before it was run. That is what stops anyone tuning the model on the test
  data until the numbers look good.

**What would raise accuracy next:** retraining the face model on blurred, compressed and dark
video, and the voice model on more phone audio, each under a test plan written first.

Full figures with 95% confidence intervals: `docs/validation-statement.md` and
`docs/benchmarks/validation_summary.json`. The methodology and the full history are in
`docs/week5-status.md` and `docs/v2-protocol.md`; Weeks 1-4 are in `docs/week1-4-status.md`.

## Showcase

- `docs/demo-pack.md` — seven clips with known results and a check that runs them through the live demo
- `docs/showcase-deck/` — the 11 slides: open `index.html` in a browser (arrows to move, N for speaker
  notes, T for the light theme, F for full screen), or `deeptrace-showcase.pdf` without a network
- `docs/showcase-talk-script.md` — what to say on each slide, with shorter versions for less time
- `docs/showcase-demo-script.md` — the three-minute demo, beat by beat, with fallbacks
- `docs/live-demo-guide.md` — everything on the demo's screens and how it works underneath, for whoever presents it
- `docs/showcase-qa.md` — likely questions and short answers, every figure measured

The live demo needs a sign-in; ask the team for the link.

## Targets

- ≥85% detection accuracy on synthetic media
- <10% false positive rate
- Public evaluation on FaceForensics++ (video) and ASVspoof (audio)
