# DeepTrace: proposal gap audit

Audit date: 2026-11-24, updated 2026-11-25. Results freeze: 2026-11-29. Showcase: 2026-12-04.
Every number is labelled **measured** (observed on a held-out set), **target** (proposal goal) or **projected** (estimate). Nothing here is claimed to be courtroom-ready or validated for forensic use. Scores remain `uncalibrated_poc_score` unless a calibration map is fitted and stated.

Status key: Met / Partly met / Not met / Changed on purpose.

| # | Proposal commitment | Status | Evidence (2026-11-24) | Gap and plan |
|---|---|---|---|---|
| 1 | Audio and video analysis for MP4, MOV, AVI, MP3, WAV, M4A | **Partly met** | `scripts/format_matrix.py` ran every format through the pipeline: 12 of 18 cases pass, 6 skipped (docs/format-matrix.md). Audio scoring is still the heuristic until the ASVspoof model is integrated. | Generate labelled ASVspoof-derived clips for MP3/WAV/M4A and rerun the matrix once the audio model is in. |
| 2 | Video: GAN artifacts, facial-region inconsistencies, unnatural blinking | **Partly met** | GAN-artifact detection is done by the trained model (frozen CLIP ViT-L/14 multi-layer head, week5-status.md section 9). Blink and facial-region features were implemented and **measured on 438 validation videos: AUC 0.36-0.62 for blinks, 0.49-0.53 for boundary/sharpness/left-right** (docs/face-signals-eval.md). They are uninformative, so they are not used for scoring. | Not claimed as detection methods. May appear in the report as labelled informational fields only. |
| 3 | Audio: mel-spectrogram, vocoder artifacts, voice-synthesis patterns | **Partly met** | `audio.py` computes a mel spectrogram and heuristic cues (spectral variability, high-frequency energy). Docstring says it is "not a trained vocoder / voice-synthesis detector". ASVspoof training and benchmarking have not started. | Step C: train, validate and benchmark on ASVspoof; report accuracy, FPR and CIs. |
| 4 | Confidence, flagged anomalies, structured report aligned with LEVA and SWGDE | **Partly met** | Report v3.0 maps SWGDE 18-Q-002 content sections and 18-V-001 v1.1 practices (hashing, working copy, inconclusive outcome); human-only fields are `NOT_PROVIDED`. LEVA publishes no deepfake-report standard that I could find, so alignment is limited to its acquisition/documentation practices. See docs/report-standards-checklist.md. | Check a generated report against the checklist, add a unit test, get a qualified examiner to review. Not validated for forensic use. |
| 5 | Web interface for upload and result retrieval, using the best trained model | **Met (prototype)** | Pipeline default is the trained CLIP head (falls back to CNN, then heuristic). Web service has login, upload, report download. Full path upload to report smoke-tested locally and on the demo. Audio still heuristic. | Swap in the trained audio model when ready. |
| 6 | Accuracy of 85% or more, FPR below 10%, on data the model never touched | **Not met on independent data** | Measured on in-distribution test sets (b3v2, fixed 0.5): targets reached as point estimates on FF++, DFD and RTFS-10k, with wide FPR confidence intervals (see week5-status.md section 6). Measured on independent SDFVD: acc 0.717, FPR 0.472, AUC 0.826 (target missed). Frozen CLIP linear probe on SDFVD: acc 0.830, FPR 0.132 (target missed). SDFVD is now development data. No audio result exists. | Step B: finish the mixed-source evaluation, run CNN leave-one-source-out and a CNN+CLIP ensemble on validation data only, find a fresh independent set for any final claim. Report the miss if it persists. |
| 7 | Sandboxed web deployment for authorized DPS staff | **Partly met** | Demo deployed (CloudFront to one EC2, app login, no DPS media). DPS-grade private design written in docs/aws-deployment-design.md (private subnets, ALB, MFA identity provider, KMS, Object Lock, WAF, GuardDuty). The demo is not DPS-grade. | DPS review and approval needed before any real media. Teardown: `python deploy/deploy_demo.py down`. |
| 8 | Data plan: de-identified or synthesized DPS-style media, FF++, ASVspoof, LEVA/SWGDE documents | **Partly met** | FF++ (c23), DFD, RTFS-10k and SDFVD are in use (week5-evaluation-protocol.md). ASVspoof not downloaded. No DPS media and no synthesized DPS-style set. LEVA/SWGDE documents not yet collected. | Steps C and F: add ASVspoof, ffmpeg-synthesized labelled clips, and the LEVA/SWGDE documents. No DPS media to AWS without DPS approval. |
| 9 | Week 6 closeout documents and finalized GitHub repo | **Not met** | The Hub repo MSITS-AI-Innovation-Hub/SyntheticMediaIntercept holds an initial commit and a README. All work is uncommitted locally. | Step I: prepare the commit (file list and message) and show it before anything is pushed. |

## Changed on purpose

| Item | Original | Now | Why |
|---|---|---|---|
| Output status | Advisory-only triage | Built as a trial-exhibit candidate with audit trail | DPS Oct 14 kickoff (docs/poc-revised-2026-10-14.md). This is a design intent, not a claim of validation. |
| Statement-vs-media consistency | Not in proposal | Hook in PoC (`backend/consistency.py`, stub), engine in Phase 2 | DPS request at the kickoff. Step E upgrades the stub to a documented prototype. |
| Video training data | FF++ only | FF++, DFD, RTFS-10k (train/val/test), SDFVD (development) | FF++-only training did not generalize; see week5-status.md. |

## Open questions that need the user

- A fresh independent video set for the final accuracy claim (options to be listed at the next status message).
- Whether a safe demo deployment is wanted, or the design document alone.
