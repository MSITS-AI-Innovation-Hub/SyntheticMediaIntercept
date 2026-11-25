# DeepTrace: Weeks 1-4 status

> **Historical document.** Kept as written on 2026-10-27. For the current state see the README, `docs/week5-status.md` and `docs/proposal-gap-audit.md`.

Source of the weekly structure: the Synthetic Media Intercept proposal
(Sept 8, 2026), Section 6. Calendar dates in that proposal are stale
(Sept-Oct); the structure is what this build follows. The Oct 14 DPS
kickoff revision (docs/poc-revised-2026-10-14.md) overlays it: reports
are courtroom-defensible, not advisory-only, with an audit trail,
two-tier reports, and calibrated scoring as a goal.

## Week 1: Kickoff and access verification; confirm scope and data sources
Done in real life, before this code build:
- DPS kickoff held Oct 14, 2026, 12:00-1:00 PM CDT.
- Scope confirmed and changed: reports are trial exhibits, audit trail
  is core architecture, two-tier reports, headline confidence score with
  per-segment evidence beneath it.
- AWS IAM invite accepted Oct 13; repo live Oct 13.
- Data sources identified: FaceForensics++ (video), ASVspoof (audio),
  LEVA/SWGDE documentation, plus de-identified / synthesized DPS samples.
- NOT done: no DPS sample media is in evidence, and Sameen's / Nischit's
  AWS account states were unconfirmed at kickoff. Do not claim otherwise.

## Week 2: Environment setup; explore analysis models and LEVA/SWGDE documentation
Done in this build:
- Runtime: Python 3.12, numpy + scipy only (requirements.txt), plus
  system ffmpeg / ffprobe for probing and decoding. No web framework:
  the upload interface uses only the Python standard library.
- Model registry: models/registry.json pins baseline versions.
- LEVA/SWGDE handling: the report uses the fields DPS asked for
  (file identity, hash, chain of custody, methods, model versions,
  per-segment findings, limitations, disclosure note). The published
  standards documents themselves are not bundled here; Sameen's report
  logic still needs a field-by-field check against them before Week 5.

## Week 3: Integrate video analysis detection models and confidence scoring
Done as a PoC baseline (not a trained model):
- backend/video.py: 1 fps frame extraction via ffmpeg, per-second
  segments, high-frequency, block-boundary, blur, and temporal signals.
- backend/scoring.py: weighted file-level score with a per-module
  breakdown and top segments. Calibration status is explicitly
  `uncalibrated_poc_score`; calibration curves are Week 5 work.
- backend/ingest.py: SHA-256 at ingest, append-only audit.jsonl.

## Week 4: Develop audio analysis module and unified report generation
Done in this build:
- backend/audio.py: ffmpeg conversion to 16 kHz mono, mel-spectrogram
  per-second segments, flatness / high-frequency / variability /
  spectral-change signals. Video files with an audio track get both
  modules; audio-only files get audio only.
- backend/report.py: one JSON report plus a two-tier Markdown report
  (plain-language summary, then technical detail), with limitations
  and a disclosure note. It never declares a file fake or authentic.
- backend/consistency.py: officer-context fields at upload and a
  stubbed consistency-check interface. The Phase 2 NLP engine is NOT
  built, and the stub never invents a contradiction.
- backend/app.py + frontend/index.html: local upload form and
  POST /analyze returning the JSON report.
- backend/cli.py: `python -m backend.cli <file>`.

## Smoke test (Oct 27-28, 2026, local only)
Generated test media with ffmpeg (a 440 Hz tone WAV and a test-pattern
MP4 with tone, 5 s each). Both ran end to end through CLI and web:
tone score 0.25 (audio only), clip score 0.44 (video 0.63, audio 0.25),
with report.json, report.md, and audit.jsonl per file. These scores
are structural smoke-test outputs only. The test media is neither
labelled real nor labelled fake, so this proves the pipeline runs, not
that it detects anything at 85% accuracy.

## Still open (Weeks 5-7, and team items)
- Week 5: benchmarking against FaceForensics++ / ASVspoof, calibration
  curves, false-positive rate with confidence intervals, refinement,
  and replacing baselines with trained models.
- Week 6: closeout documents and repo finalization.
- Week 7: Showcase presentation.
- Team: add Sameen and Nischit as repo collaborators; confirm their
  AWS states; field-by-field LEVA/SWGDE check; DPS sample media.
- Nothing in this build has been pushed to GitHub. Local git status
  is uncommitted; pushing is a separate step for Pramish to approve.
