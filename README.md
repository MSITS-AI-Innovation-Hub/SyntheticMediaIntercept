# DeepTrace

AI-assisted deepfake detection for audio and video files, built by **Synthetic Media Intercept** (Mississippi AI Innovation Hub) for the Mississippi Department of Public Safety (DPS).

DeepTrace analyzes uploaded media for indicators of synthetic manipulation, produces a confidence assessment, flags specific anomalies, and generates a structured output report aligned with LEVA and SWGDE standards. **Note: the advisory-only framing in the original proposal was superseded at the Oct 14 DPS kickoff. Reports are now built to be courtroom-defensible trial exhibits, with a chain-of-custody audit trail. See docs/poc-revised-2026-10-14.md.**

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

## Quickstart (Weeks 1-4 built)

Requirements: Python 3.12, `pip install -r requirements.txt`, and system
ffmpeg / ffprobe.

```bash
python -m backend.cli /path/to/media.mp4
python -m backend.app   # web upload at http://localhost:8000
python tests/test_pipeline.py
```

Each run writes `reports/<sha256[:12]>/report.json`, `report.md`
(two-tier: plain-language summary, then technical detail), and
`audit.jsonl` (SHA-256 ingest hash plus every processing step).
Week-by-week status, including what is deliberately not done yet, is in
docs/week1-4-status.md.

## Targets

- ≥85% detection accuracy on synthetic media
- <10% false positive rate
- Public evaluation on FaceForensics++ (video) and ASVspoof (audio)
