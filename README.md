# DeepTrace (Synthetic Media Intercept)

A Mississippi Artificial Intelligence Innovation Hub Proof of Concept for screening video and audio files for signs of AI-generated or AI-altered content. Developed by the **Synthetic Media Intercept** student team at the University of Southern Mississippi for the Mississippi Department of Public Safety (DPS).

## Overview

This repository contains the code and documentation for an Artificial Intelligence Innovation Hub Proof of Concept focused on checking digital video and audio evidence for deepfakes. The PoC was developed to explore whether an AI-enabled approach could help examiners at DPS decide which recordings need a closer look, by scoring a file, stating how often that kind of score is wrong, and recording a chain-of-custody trail. The project demonstrates feasibility within a limited prototype environment and is not a production-ready solution.

## Agency Problem

DPS receives video and audio as evidence, and its reports can be used in court. Examiners need a repeatable way to tell whether a recording shows signs of synthetic manipulation, and a report that discloses how reliable that judgement is and how the file was handled. The PoC explores one answer: a detector that returns a score plus its measured error rates, never a yes or no, with every processing step logged.

## PoC Scope and Demonstrated Capabilities

What the PoC demonstrates (all measured on public research datasets, no DPS media):

- **Video analysis.** Face detection (YuNet), a frozen CLIP ViT-L/14 image model, and a small trained logistic head, scored on up to 8 frames per video.
- **Voice analysis.** A frozen wav2vec2 XLS-R 300M model with a trained logistic head, scored on 4-second windows (up to 16 windows, about 64 seconds, per file).
- **Chain of custody.** SHA-256 of the original at ingest, analysis on a hash-verified working copy, and an append-only audit log of every step and model version.
- **Two-tier reports.** A plain-language summary for investigators and a technical layer for analysts, structured after SWGDE 18-Q-002. Results are worded as flagged, not flagged or inconclusive, never as a verdict.
- **Benchmark harness.** Scripts, split lists and run records so each reported number can be traced and re-run, with 95% confidence intervals.
- **Local web interface and command line.** Upload, report, compare, case list and audit log.

Not demonstrated or out of scope: real DPS media, real-time analysis, statement-versus-media consistency checking (an interface stub only), validated forensic use, and a DPS-grade secured deployment. See [docs/limitations.md](docs/limitations.md).

## Architecture Overview

```
media file --> ingest (SHA-256, working copy, audit log)
                 |--> video: YuNet face crops --> CLIP ViT-L/14 (frozen) --> logistic head --> video score
                 |--> audio: 4 s windows      --> wav2vec2 XLS-R (frozen) --> logistic head --> voice score
                 v
              scoring (flagged / not flagged / inconclusive) --> two-tier report (HTML, Markdown, JSON) + audit.jsonl
```

If a trained model cannot run, the pipeline falls back to a heuristic baseline and the report says so. Details, the web service and the retired cloud sandbox are in [docs/architecture.md](docs/architecture.md).

## Repository Structure

This repository keeps the layout the team developed in rather than the Hub baseline folder names. The mapping is:

| Folder | Contents | Hub baseline equivalent |
|---|---|---|
| `backend/` | Pipeline, scoring, report generator, web service and its static front end (`static/`), unit tests (`backend/tests/`) | `src/backend/`, `src/frontend/`, `tests/` |
| `scripts/` | Training, feature extraction, benchmark and evaluation scripts | `scripts/` |
| `models/` | Small trained heads, their configs, `registry.json` (pinned backbones, file hashes) | `src/shared/` |
| `deploy/` | AWS sandbox deployment and batch-job scripts, retired (the original account is closed) | `infra/` |
| `docs/` | Documentation, evaluation protocols, run records in `docs/benchmarks/` | `docs/` |
| `docs/images/` | Architecture diagram | `docs/images/` |
| `demos/screenshots/` | Public-safe screenshots | `demos/screenshots/` |
| `tests/` | End-to-end checks (`test_pipeline.py`, `test_web.py`) | `tests/` |
| `data/` | Empty placeholders only; no data is included | `data/sample/`, `data/synthetic/` |

## Setup

Prerequisites: Python 3.10 or newer, `ffmpeg` and `ffprobe` on the PATH. A GPU is not required to run the service; the trained models run on CPU.

```bash
git clone https://github.com/MSITS-AI-Innovation-Hub/SyntheticMediaIntercept.git
cd SyntheticMediaIntercept
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -e "backend[dev]"                         # core, web service, tests
pip install torch transformers opencv-python timm     # optional: trained models
```

Without the optional packages the pipeline still runs, on the heuristic baselines, and every report says so. Full steps and known setup issues are in [docs/setup.md](docs/setup.md).

## Configuration

Copy `.env.example` to `.env` and set the values; `.env.example` lists every variable with a placeholder. Secrets are never committed. The pinned backbones (CLIP and wav2vec2) are downloaded from Hugging Face on first use.

## Data Notes

This repository does not include real data. No DPS media was used at any point. The datasets named below are public research datasets that must be obtained from their owners under their own terms; this repository carries only split lists (file identifiers), metrics and run records. See [docs/data-notes.md](docs/data-notes.md).

## Usage

```bash
# Analyse one file; writes reports/<sha256[:12]>/report.{json,md,html} and audit.jsonl
python -m backend.cli /path/to/media.mp4

# Local web service at http://127.0.0.1:8000 (sign-in required)
export DEEPTRACE_USERS="{\"analyst\": \"$(python -m backend.app --hash)\"}"
export DEEPTRACE_SESSION_SECRET="$(python -c 'import secrets; print(secrets.token_hex(32))')"
export DEEPTRACE_COOKIE_SECURE=0        # local http only
python -m backend.app
```

| Dashboard | Report summary |
|---|---|
| ![Dashboard with analysis counts and demo clip results](demos/screenshots/dashboard-dark.png) | ![Report summary: score gauge, model scores and file examined](demos/screenshots/report-summary-light.png) |

Screenshots show a locally run build with public research clips; faces from the datasets were cropped out of the published images.

## Testing and Evaluation

```bash
(cd backend && python -m pytest -q) && python tests/test_pipeline.py && python tests/test_web.py
```

The test suite runs in GitHub Actions (`.github/workflows/tests.yml`). Model evaluation followed protocols written before the runs, with test sets scored once and no threshold tuned on test data. Targets from the proposal were at least 85% accuracy and under 10% of real files wrongly flagged. Key measured results:

| Test (measured) | Accuracy | Real files wrongly flagged |
|---|---|---|
| Faces, footage like the training sources (FaceForensics++, DFD, RTFS-10k test sets) | 93-96% | 2-9% (95% intervals reach 10-16%) |
| Faces, a dataset never seen in training (Celeb-DF v2, 518 videos) | 73% | 70% |
| Faces, same clips clean vs. heavily compressed to 360p | 95% vs. 67% | 7% vs. 53% |
| Voice v2.1, phone and VoIP codecs (ASVspoof 2021 LA) | catches 99.5% of fakes | 18.5% |
| Voice v2.1, fresh voice-deepfake sample (ASVspoof 2021 DF) | catches 99.8% of fakes | 16.0% |
| Voice v2.1, real GSM mobile-phone audio | | 71% |

So the targets are met as point estimates only on footage like the training data, and are **not** met on unfamiliar or degraded media or on real-world voice recordings. The full figures with confidence intervals, how they were obtained and what they do and do not support are in [docs/validation-statement.md](docs/validation-statement.md); how to re-run them is in [docs/testing.md](docs/testing.md).

## Limitations

This PoC was developed within a limited timeline and controlled environment. It may contain simplified workflows, mock integrations, limited testing coverage, and prototype user interfaces. It does not claim that any file is authentic or fake, has not been validated for forensic use, and has not been tested on DPS media, body-camera footage, or current voice-cloning systems. Read [docs/limitations.md](docs/limitations.md) before any reuse.

## Disclaimer

This repository contains code and supporting materials developed as part of a Mississippi Artificial Intelligence Innovation Hub Proof of Concept project. The contents are provided for prototype demonstration purposes. They are not production ready by default and may include simplified workflows, incomplete security guardrails, placeholder integrations, or reduced controls appropriate only for a Proof-of-Concept environment. The repository should not be used with production data or in production environments without additional architecture, security, privacy, testing, and stakeholder review.

## License

MIT. See [LICENSE](LICENSE). Pretrained backbones (CLIP ViT-L/14, wav2vec2 XLS-R 300M) and the YuNet face detector are third-party models with their own licenses, listed in [docs/data-notes.md](docs/data-notes.md).

## Contributors

- **Pramish Pandey**: backend, data engineering, AI model integration, audio and video pipeline
- **Sameen Chand**: front end, AI engineering, accuracy testing, report logic
- **Nischit Sharma**: full-stack development, system integration, accuracy benchmarking

Developed through the Mississippi AI Innovation Hub with the Mississippi Department of Public Safety as agency partner.
