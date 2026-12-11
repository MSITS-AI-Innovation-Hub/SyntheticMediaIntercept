# Architecture

DeepTrace is a batch analysis pipeline with a small web front end. It runs on one machine and needs no cloud service. The diagram below matches the code in `backend/` as released.

![Architecture: ingest, video and audio models, scoring, report and audit log](images/architecture.svg)

## Components

| Component | Where | What it does |
|---|---|---|
| Ingest | `backend/ingest.py` | Hashes the original (SHA-256), makes a working copy, checks the hashes match, and opens the append-only audit log (`audit.jsonl`). All later steps use the working copy. |
| Video module | `backend/video_clip.py`, `scripts/deeptrace_face.py` | Finds faces with the YuNet detector, crops and scores up to 8 frames with a frozen CLIP ViT-L/14 model, then a trained logistic head and Platt scaling. |
| Video fallbacks | `backend/video_trained.py`, `backend/video.py` | An EfficientNet-B3 model, then a heuristic baseline, used only if the CLIP path cannot score the file. The report records why. |
| Audio module | `backend/audio_trained.py` | Cuts the audio into 4-second windows (up to 16 spread across the file, near-silent ones skipped), takes hidden states from a frozen wav2vec2 XLS-R 300M model, and applies a trained logistic head. A heuristic baseline (`backend/audio.py`) is the fallback. |
| Scoring | `backend/scoring.py` | Combines module scores into one of three outcomes (flagged, not flagged, inconclusive) and records which calibration applied. Heuristic scores never set the result when a trained model scored the file. |
| Consistency check | `backend/consistency.py` | An interface stub for comparing an officer's statement with the media. Not implemented in the PoC. |
| Report | `backend/report.py`, `backend/report_html.py`, `backend/visuals.py` | Writes `report.json`, `report.md` and `report.html`: a plain-language tier and a technical tier with the known error rates, structured after SWGDE 18-Q-002. Re-analysis moves the earlier report to `previous/`. |
| Web service | `backend/web.py`, `backend/ui.py`, `backend/static/` | FastAPI app with sign-in, upload with live progress, report pages, playback of a viewing copy, compare, case list and audit log. One login realm, no per-user case separation. |
| Benchmark harness | `backend/deeptrace/benchmark/`, `scripts/run_*_benchmark.py` | Runs a detector over a manifest once and writes metrics with 95% confidence intervals and a run record. |
| Model registry | `models/registry.json` | Pins each backbone to an exact Hugging Face revision and lists file hashes for each head. |

## Data flow

1. A file arrives through the CLI or the web upload.
2. Ingest fingerprints it and creates a hash-verified working copy.
3. The video and audio modules score what the file contains, each writing steps and model versions to the audit log.
4. Scoring maps the scores to an outcome and attaches the error rates measured for that kind of file.
5. The report is written, hashed, and listed in the audit log.

## Models

| Stream | Model | Trained part | Weights in the repository |
|---|---|---|---|
| Video | CLIP ViT-L/14, frozen (pinned revision in the registry) | Logistic head on FaceForensics++, DFD and RTFS-10k training crops | `models/clip_ml_head.npz` |
| Audio | wav2vec2 XLS-R 300M, frozen (pinned revision) | Logistic head v2.1, layers 3, 6 and 9 | `models/audio_w2v2_head.npz` |
| Face detection | YuNet (OpenCV Zoo, MIT) | None | `models/face_detection_yunet_2023mar.onnx` |

The backbones are not stored here; they are downloaded from Hugging Face on first use. The two EfficientNet checkpoints listed in the registry are not in the repository.

## Deployment context

The PoC ran in two settings. The supported one for reuse is **local**: `python -m backend.cli` or `python -m backend.app` on a developer machine. During the project the team also ran a sandbox copy of the web service on Amazon Web Services (one virtual machine behind a CDN with a login, no real case media) and used short-lived GPU instances for training and large test runs. **That AWS account has been closed.** The scripts in `deploy/` are kept as a reference for how the sandbox was assembled; they are not needed to run or test the PoC, and `docs/aws-deployment-design.md` describes what a DPS-grade deployment would add (private network, managed identity, encryption, write-once storage), none of which was built.

## Known divergences

- Blink and facial-region features were implemented and measured on validation data. They were uninformative (`docs/face-signals-eval.md`) and are not used for scoring.
- Scores are ranking scores, not probabilities. Video scores are Platt scaled on validation data; the voice head is not calibrated beyond its training fit.
