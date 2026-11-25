# Week 5 evaluation protocol (written 2026-11-22, before the improved model was trained or tested)

Purpose: improve detection accuracy without tuning on test data. Everything below was fixed before training the improved model. Results from `week5-status.md` sections 1 to 4 stay as recorded.

## Data sources and splits (identity-disjoint)
| Source | Real | Fake | Split unit | Use |
|---|---|---|---|---|
| FF++ (c23) | YouTube originals | Deepfakes, Face2Face, FaceSwap, NeuralTextures | video ID (official split) | train + val from the existing 800-video set; **test = the existing 104-video benchmark manifest, unchanged** |
| DFD (c23) | actor originals | DeepFakeDetection | **actor**. Test actors 03, 08, 13, 18, 23, 28; val actors 02, 07, 12, 17, 22; train = the other 17. A fake belongs to a partition only if both its actors do. | train, val, test (new test, 52 real + 52 fake, even-stride sample). The earlier 104-video DFD manifest touches nearly every actor, so it is **development-only** from now on and is not a test set. |
| RTFS-10k (Hugging Face `key0303/rtfs-10k`, CC BY-SA 4.0) | `original_videos` clips | `inswapper`, `uniface` face swaps | **YouTube video id** (int(sha1(id), 16) mod 10: 0 = test, 1 = val, else train); a fake always follows its target clip | train, val, test (test = 100 real clips + 100 fakes, one fake per real clip alternating generators) |
| SDFVD (Mendeley, CC BY 4.0) | all | all | n/a | **not used**: programmatic download unavailable on 2026-11-22 (Mendeley API returned HTTP 502). Recorded here so the omission is visible. |

RTFS clips are re-encoded with one fixed ffmpeg setting (H.264, CRF 23, max height 720, no audio) before face extraction, for real and fake alike, so encoding differences cannot separate the classes.

## Rules
1. No test video, and no video sharing an identity (actor, YouTube id, FF++ identity) with a test video, is used for training, validation, model selection, calibration or threshold choice.
2. Model, hyperparameters and epoch are selected on pooled validation video-level AUC only. Calibration (Platt) and the operating threshold are fitted on pooled validation videos only. The operating threshold is the lowest score keeping validation false-positive rate at or below 10%; the reported results use that threshold, and also the fixed 0.5 on the calibrated score.
3. Each test set is run once per final configuration. If a configuration is changed after seeing test results, the earlier run is kept in the record and the change is stated.
4. Every test set is reported separately with Wilson 95% intervals, including unfavourable ones. Nothing is dropped. A pooled figure is added only as a summary.
5. Scores remain `uncalibrated_poc_score` in reports unless this protocol's Platt map is cited with its validation data. Nothing here is courtroom-ready.
6. FF++ and DFD terms of use apply; videos are not copied to AWS or shared.
