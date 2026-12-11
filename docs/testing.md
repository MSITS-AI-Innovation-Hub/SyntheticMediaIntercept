# Testing and validation

Two kinds of checking were done: software tests (does the code do what it says) and model evaluation (how often is the detector wrong, and on what).

## Software tests

| What | Command | Covers |
|---|---|---|
| Unit tests | `cd backend && python -m pytest -q -rs` | Scoring, metrics, detectors, report HTML, playback, retention, model registry hashes, web sign-in, upload, guest access, concurrency, and a test that fails if the frozen validation figures are edited |
| Pipeline smoke test | `python tests/test_pipeline.py` | Ingest to report on a synthetic clip |
| Web end to end | `python tests/test_web.py` | Sign-in, upload, report, audit log |

GitHub Actions runs all three on Python 3.10, 3.12 and 3.13 for every pull request (`.github/workflows/tests.yml`). There is no load, accessibility or penetration testing.

## Model evaluation method

- **Protocols first.** Plans were written before each run: `docs/week5-evaluation-protocol.md`, `docs/audio-codec-protocol.md`, `docs/post-freeze-evaluation-protocol.md`, `docs/v2-protocol.md`.
- **Test sets scored once.** Thresholds, calibration and model choices were made on training and validation data only. Test sets share no video, file name or identity with training data; the check is `docs/benchmarks/split_ids/disjointness_check.json` and `scripts/export_split_ids.py`.
- **Results frozen.** The first set of results was frozen on 2026-11-26 (`docs/benchmarks/validation_summary.json`); a test fails if they change. Later measurements are added as dated entries (`docs/benchmarks/post_freeze_results.json`).
- **Every result reported**, including those that miss the targets, with 95% confidence intervals (Wilson for rates, bootstrap for AUC). A retraining attempt that broke one of its own rules (voice v2) was not shipped and stays on record.
- **Run records** for each reported number are in `docs/benchmarks/runs/`.

## Key results (measured)

Proposal targets: accuracy of at least 85%, and under 10% of real files wrongly flagged.

| Test | Result | Targets met? |
|---|---|---|
| Faces on FaceForensics++, DFD and RTFS-10k test sets | accuracy 93-96%, real files wrongly flagged 2-9% (upper confidence limits 10-16%) | As point estimates only |
| Faces, leave one training source out | accuracy 65-84% | No |
| Faces on Celeb-DF v2 (never used for any choice, 518 videos) | accuracy 73.0%, real wrongly flagged 70.2% (95% CI 63.1-76.5%), AUC 0.82 | No |
| Faces under body-camera-like degradation (post-freeze) | wrongly flagged 17% at 480p, 43-53% at 360p heavy compression, 26-41% with motion blur; in low light often no face found | No |
| Voice, ASVspoof 2019 LA eval (71,237 clips, v1) | accuracy 99.5% clean, real wrongly flagged 0.27% | Yes, on this benchmark |
| Voice v1 on In-the-Wild (real-world speech) | real wrongly flagged 44.2%, fakes caught 99.4%, AUC 0.96 | No |
| Voice v2.1, ASVspoof 2021 LA (phone and VoIP codecs) | real wrongly flagged 18.5% (v1: 25.8%), fakes caught 99.5% | No |
| Voice v2.1, ASVspoof 2021 DF fresh sample | real wrongly flagged 16.0% (v1: 22.0%), fakes caught 99.8% | No |
| Voice v2.1, real GSM mobile-phone audio | real wrongly flagged 71% | No |

How to read them: the detector ranks fakes above real files well, but its fixed 0.5 cut-off, fitted on clean data, does not carry over to unfamiliar or degraded recordings. The reports print these error rates beside every result. Full text: `docs/validation-statement.md`.

## Re-running an evaluation

Requires the public datasets (see [data-notes.md](data-notes.md)) placed under `data/raw/`, which is git-ignored. The records show which script produced each result:

```bash
python scripts/export_split_ids.py                         # rebuild split lists and the disjointness check
python scripts/run_clip_benchmark.py --help                # video head on a manifest
python scripts/run_audio_benchmark.py --manifest M.csv --dataset-name NAME --out DIR
python scripts/summarize_postfreeze.py RUNS_DIR --out docs/benchmarks/post_freeze_results.json
```

Manifest builders are `scripts/build_ffpp_manifest.py` and `scripts/build_eval_manifests.py`. The GPU batch scripts used on AWS are in `deploy/jobs/`.

## Not tested

DPS media, body-camera, CCTV and real telephone-call recordings beyond the simulated and GSM conditions above, current voice-cloning systems, adversarial attempts to evade the detector, other languages, long video coverage and timing, and head-to-head comparison with other detectors.
