# DeepTrace

AI-assisted deepfake detection for audio and video files, built by **Synthetic Media Intercept** (Mississippi AI Innovation Hub) for the Mississippi Department of Public Safety (DPS).

DeepTrace analyzes uploaded media for indicators of synthetic manipulation, produces a confidence assessment, flags specific anomalies, and generates a structured output report aligned with LEVA and SWGDE standards. **Outputs are advisory only — not for legally admissible forensic certification.**

## Team

- **Pramish Pandey** — Backend Developer & Data Engineer (AI model integration, backend logic, audio/video processing pipeline)
- **Sameen Chand** — Frontend Developer & AI Engineer (web dashboard UI/UX, accuracy testing, LEVA/SWGDE-aligned report logic)
- **Nischit Sharma** — Full-stack development, system integration, accuracy benchmarking

## Repository layout

- `backend/` — API, processing pipeline, model orchestration
- `frontend/` — web dashboard (upload + result retrieval)
- `models/` — video/audio detection models and confidence scoring
- `reports/` — structured report generation (LEVA/SWGDE-aligned)
- `docs/` — standards notes, design docs
- `data/` — datasets (never commit real case media; `data/raw` is git-ignored except the placeholder)

## Quickstart

TBD — Week 1: environment setup and thinnest end-to-end pipeline (upload one MP4 → run one video model → emit one structured report).

## Targets

- ≥85% detection accuracy on synthetic media
- <10% false positive rate
- Public evaluation on FaceForensics++ (video) and ASVspoof (audio)
