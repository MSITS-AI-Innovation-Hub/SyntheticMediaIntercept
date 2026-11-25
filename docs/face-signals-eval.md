# Blink and facial-region signals: evaluation (proposal commitment 2)

Status: **measured**, validation videos only (no test set touched, nothing tuned or selected on it).
Script: `scripts/face_signals.py` (MediaPipe FaceLandmarker blendshapes + face-oval ring analysis, ~12 fps, first 20 s).
Raw per-video values: `runs/face_signals_val.csv`.

Data: 438 validation videos with a usable face (217 fake, 221 real) from FF++, DFD and RTFS-10k.

| Signal | What it measures | Pooled AUC | FF++ | DFD | RTFS-10k |
|---|---|---|---|---|---|
| blink_count | blinks in clip | 0.357 | 0.41 | 0.69 | 0.22 |
| blink_rate_per_min | blinks per minute | 0.371 | 0.42 | 0.69 | 0.23 |
| blink_duration_ms | mean closed-eye run | 0.426 | 0.48 | 0.74 | 0.28 |
| eye_open_frac | fraction of frames eyes open | 0.621 | 0.57 | 0.29 | 0.76 |
| ring_dE_mean | Lab colour step across face boundary | 0.501 | 0.49 | 0.55 | 0.49 |
| ring_dE_std | variation of that step over time | 0.497 | 0.48 | 0.67 | 0.47 |
| sharp_ratio_mean | Laplacian variance inside / outside boundary | 0.528 | 0.53 | 0.50 | 0.54 |
| lr_dE_mean | left/right face-half colour difference | 0.488 | 0.48 | 0.49 | 0.49 |

AUC 0.5 = chance. AUCs below 0.5 mean fakes have *more* of the signal than reals for that feature.

## Reading
- No hand-crafted signal separates real from fake in a way that holds across sources. The blink signals flip direction
  between sources (DFD 0.69 vs RTFS-10k 0.22), which indicates they track how each dataset was filmed, not fakeness.
- Modern face-swap and generated videos in these sets blink normally, so the classic blink cue from older deepfake
  literature is not usable here.
- The boundary-contrast and sharpness features sit at chance after the crops/compression used in these sets.

## Decision
- The trained frozen-CLIP head (see week5-status.md section 9) is the detector. These signals are **not** used for scoring.
- Audit status for commitment 2: **Partly met**. GAN-artifact detection is delivered via the trained model;
  blink and facial-region inconsistency were implemented as measurements, tested, found uninformative, and are
  not claimed as detection methods. They can be added to the report as informational fields only, clearly labelled.
- Limitation: single-face MediaPipe pipeline, 12 fps, 20 s cap; poor on profile views and heavy compression.
