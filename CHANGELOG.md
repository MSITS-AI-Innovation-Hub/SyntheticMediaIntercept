# Changelog

Dates are 2026. Pull request numbers refer to the team's development repository.

## 2026-12-11: Hub release

- Prepared the repository for the Innovation Hub public release: README, `docs/` set (architecture, setup, testing, data notes, limitations, handoff), architecture diagram, MIT license, `.env.example`, stricter `.gitignore`.
- Replaced account identifiers, a bucket name, a demo address and local user paths with placeholders in files and history. Removed presenter material (slides, scripts, QR code) and screenshots that showed dataset faces.
- The AWS sandbox is retired; its scripts remain as reference.

## 2026-12-03 to 2026-12-07: Showcase polish

- Report page plays the file with each model's scores marked on a shared clock (#38, #39).
- Report layout: answer first, detail folded (#41, #42).
- Stale files and wording cleaned up (#40).

## 2026-11-29: Voice model v2.1 (#31, #32)

- Voice head retrained on ASVspoof 2019 LA and In-the-Wild training speakers with a degraded copy of every clip, under a protocol written before the run. Replaced v1 after passing its rule on two fresh test sets. Does not meet the 10% false-positive target (18.5% and 16.0%).
- The first retrain (v2) failed one of its own rules and was not used.

## 2026-11-26 to 2026-11-27: Results frozen, field-condition tests

- Validation results frozen on 2026-11-26 with a test that fails if they change (#12).
- Post-freeze evaluation of compressed, blurred, dark and low-frame-rate video, and of real-world and codec-processed audio (#18).
- Pipeline scores the 8 frames per video that the models were validated on (#21).
- Web front end and console UI (#14, #17); sign-in for the web service (#16).

## 2026-11-23 to 2026-11-25: Trained models, web service, CI

- Trained video heads (EfficientNet, then a frozen CLIP ViT-L/14 head, selected) and an audio head on frozen wav2vec2 XLS-R (#11).
- Web upload hardening (#4); GitHub Actions on Python 3.10, 3.12, 3.13 (#5); web service (#8); run records, split lists and model registry (#9, #10).

## 2026-11-10: Benchmark harness

- Detector interface, benchmark runner and metrics with confidence intervals (#1 to #3).

## 2026-10-13 to 2026-10-27: Weeks 1 to 4

- Initial scaffold (Oct 13). Revised PoC design after the Oct 14 agency kickoff.
- Heuristic video and audio baselines, uncalibrated scoring, two-tier reports, SHA-256 audit trail, command line and web upload (Oct 27).
