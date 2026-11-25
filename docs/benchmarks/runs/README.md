# Benchmark run records

Copies of the local `runs/` directory, unmodified. The docs under `docs/` cite these files as
`runs/<name>`; the same file is at `docs/benchmarks/runs/<name>` here. `runs/` itself is not
tracked.

- `<name>.json/<uuid>.json` (a directory per benchmark run) is the run record written by
  `scripts/run_detector_benchmark.py`, `run_effnet_benchmark.py` or `run_clip_benchmark.py`.
  `b3_*` and `b3v2_*` are the EfficientNet-B3 runs, `baseline_*` the heuristic baseline,
  `clipml_*` the CLIP multi-layer head, `diag_*` the SDFVD diagnostics.
- Bare `<uuid>.json` files at this level are the Week 1 to 5 baseline runs named by ID in
  `docs/week5-status.md`.
- `loso_cnn/` holds the leave-one-source-out CNN configs and held-out scores.
- `*.log`, `*.out` and `*.err` are stdout and stderr from the fetch, extraction, training and
  scoring scripts. The `.err` files include tracebacks from failed or restarted attempts and
  therefore contain local Windows paths. Empty files were not copied.
- The CLIP unseen-source figures are in `../clip_ml_loso.json` and the training and validation
  video lists are in `../split_ids/`.