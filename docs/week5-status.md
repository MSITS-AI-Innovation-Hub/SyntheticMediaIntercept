# Week 5 status: benchmarking

Status (updated 2026-11-25): sections are kept as recorded, in date order. Current position: the video model (frozen CLIP ViT-L/14 head, section 9) meets the 85% / 10% FPR targets as point estimates only on sources it was trained on; on the independent Celeb-DF v2 test (section 10) it flags 70% of real videos. The audio model (section 11) meets the targets on ASVspoof 2019 LA and in one small out-of-domain check. Nothing here is courtroom-ready or validated for forensic use. Section 1-2 figures are heuristic `uncalibrated_poc_score` values.

## 1. Smoke test (earlier, not a real benchmark)

12 local files built from ffmpeg test patterns: 58.3% accuracy, 16.7% recall, 0% false-positive rate.
Provenance: these figures come from the Week 5 task brief. No run record or harness commit for this test exists in this repository, so they are carried over as reported and are not reproducible from the repo. They are kept unchanged. No DPS media, no FaceForensics++ and no ASVspoof data was used.

## 2. Real video benchmark: FaceForensics++ subset (2026-11-21)

### Dataset
- Source: FaceForensics++, https://github.com/ondyari/FaceForensics. Access granted by the FaceForensics authors by email on 2026-11-11.
- Download: `faceforensics_download_v4.py --server EU2`, compression `c23`, videos only. `-d original -n 60` and `-d <Method> -n 20` for Deepfakes, Face2Face, FaceSwap, NeuralTextures. That is 140 mp4 files (233 MB) downloaded.
- Manifest: `docs/benchmarks/ffpp_c23_subset_manifest.csv` (copy of `data/raw/ffpp_dl/manifest.csv`; paths are relative to the original location, which is git-ignored). SHA-256 `a0f400a12abde53e8c203ac7836fdbe1668ee06496dd9d77264a4333c4eaf628`. Dataset fingerprint (runner) `805b811af61090898c594f404a05d4e28b1fdc9ab93e61885e8afa9fbdcd28f2`.
- Sample: n = 104, balanced. 52 real (label 0, `original_sequences/youtube`) and 52 synthetic (label 1), 13 per method: Deepfakes, Face2Face, FaceSwap, NeuralTextures.
- Selection: first k files in sorted filename order, from the first N entries of the server's file list. No detector score was used in selection.
- Split: NOT the official FF++ train/val/test split. The 52 identities in the set fall in all three official splits (32 train, 10 val, 10 test), so this set is a held-out test set only for models that exclude these IDs.

### Runs
- Harness: `python -m deeptrace.benchmark.runner` (`backend/deeptrace/benchmark/`), run from `backend/`. Fixed threshold 0.5, seed 0, 2000 bootstrap resamples. Threshold was not changed.
- Code: `main` at 95c661f (working tree "dirty": CRLF line endings plus untracked `scripts/`, `runs/`). The Weeks 1-4 baseline modules are identical to `d0cc291` apart from line endings.
- Environment: Windows 11, Python 3.13.3 (venv outside the repo), numpy 2.5.5, scipy 1.18.1, ffmpeg 9.1 (gyan.dev essentials build). CPU only. The RTX 4060 (8 GB) is present, but the heuristic baselines do not use the GPU.
- Run IDs: `pipeline-baseline` e9ae1785-5797-4485-8ee8-e05dbf3247d3. `video-baseline` 0df2a714-5434-480f-9d64-ac029c9a605e. Files in `runs/` (git status: untracked). 0 of 104 files failed.

### Results (identical for both detectors; 95% intervals are Wilson, AUC is bootstrap)

| Metric | Value | 95% CI |
|---|---|---|
| Accuracy | 0.500 (52/104) | 0.406 to 0.594 |
| True positive rate (recall) | 1.000 (52/52) | 0.931 to 1.000 |
| False-positive rate | 1.000 (52/52) | 0.931 to 1.000 |
| Precision | 0.500 | n/a |
| ROC AUC | 0.604 | 0.491 to 0.713 |
| EER | 0.462 | n/a |

Confusion matrix at 0.5: TP 52, FP 52, TN 0, FN 0.
Targets: 85%+ accuracy and under 10% false positives. Result: NOT MET (accuracy 50.0%, FPR 100%).
Calibration (uncalibrated scores): 62 files in 0.5-0.6 (45.2% synthetic), 36 in 0.6-0.7 (55.6%), 6 in 0.7-0.8 (66.7%); ECE 0.096. All 104 scores fall in 0.508 to 0.725, so the bins say little. No calibration map was fitted.

### Diagnosis
1. Threshold/scale: every file scored at or above 0.508 (real median 0.569, range 0.508 to 0.715; synthetic median 0.596, range 0.525 to 0.725), so 0.5 flags everything. The cause is the score formula: the blockiness feature is 0.991 to 1.000 for every file, so it adds a constant ~0.25, and high_frequency is 0.25 to 1.0 with a median of 0.56 on real files.
2. The signal is weak, so the threshold is not the only problem: AUC 0.604 (CI includes 0.49), EER 0.462. The best possible threshold on this set would still give about 54% balanced accuracy.
3. Per-feature AUC (synthetic > real): high_frequency 0.593, blockiness 0.502, blur 0.406, temporal 0.552. Blur points the wrong way (synthetic frames are sharper than real ones, but blur is scored as anomalous). High_frequency is higher on synthetic files (median 0.84 vs 0.56), but whether that is a manipulation artifact or an encoding/resolution difference was not tested.
4. No manipulation type is detected: AUC against real is 0.597 (Deepfakes), 0.614 (Face2Face), 0.611 (FaceSwap), 0.595 (NeuralTextures). Frames carrying any flag: 17.6 on average for both real and synthetic files.
5. Audio: none of the 104 files has an audio stream, and the pipeline-baseline scores equal the video-baseline scores exactly. FF++ cannot exercise the audio module; that needs ASVspoof.
6. Not tested: the proposal's blinking and facial-region signals. The baseline samples at 1 fps on a 320 px downscale of the whole frame and does no face localisation.
Diagnostic data: `runs/diag_video_features.csv` (script: `scripts/diag_video_features.py`, calls `analyze_video` unchanged).

### Limits
- n = 104, from one dataset, one compression level (c23), four manipulation methods, YouTube source videos. CIs are wide (accuracy +/- ~9 points).
- Not the official split, and fake and real videos share identities (all 52 fakes use identities that also appear in the real set).
- Video only. No audio was benchmarked. No DPS media was used. Results do not generalise to other generators, compression levels or body-cam footage.
- Not calibrated. Not a validated forensic method.

### Next
Trained-model replacement plan: `docs/week5-trained-model-plan.md` (not trained yet).

## 3. Trained model on the same benchmark (2026-11-21)

Status: first trained model, run once on the held-out set. Better than the heuristics, still short of both PoC targets.

### Model and training
- Model: `timm` `efficientnet_b0` (ImageNet `ra_in1k` weights), one-logit head. Input: 224 x 224 face crop (OpenCV YuNet detector, box expanded 1.3x), 8 evenly spaced frames per video, video score = mean logit over the crops, then a Platt map.
- Train data: 300 real + 300 synthetic videos from the official FF++ train split (74 to 76 per method), c23, 4,790 crops. Val data: 100 real + 100 synthetic from the val split, 1,594 crops. Both fetched with `scripts/ffpp_fetch_ids.py`.
- No leakage: no train or val video uses any of the 52 identities in the benchmark manifest (checked: 0 rows touch them), and train and val share no identities. The benchmark set was not used for epoch selection, calibration or any setting.
- Training: AdamW lr 1e-4, weight decay 1e-2, cosine schedule, 5 epochs, batch size 32, fp16 autocast, flip and mild brightness/contrast augmentation, seed 0, RTX 4060 (peak PyTorch VRAM 1.54 GB; first epoch 292 s with cold file cache, about 10 s per epoch after). Best epoch by val video AUC: epoch 5 (0.8427; val frame AUC 0.788).
- Calibration: Platt scaling fitted on the 200 val videos only (coef 0.2787, intercept 0.4257). This is the one fitted calibration map; it is valid only as a fit to FF++ val-split videos and has not been validated on any other data.
- Versions: weights `dabd2ebe732b...` (sha256 prefix), torch 2.6.0+cu124, timm 1.0.31, Python 3.13.3, numpy 2.5.4. Files: `models/effnet_b0_ffpp.pt`, `models/effnet_b0_ffpp.platt.json`. Code: `scripts/` (uncommitted).

### Results on the 104-video benchmark (run 7832ec50-4eee-4bd8-a791-3e285e135781; fixed threshold 0.5 on the calibrated score; 0 failures)

| Metric | Value | 95% CI |
|---|---|---|
| Accuracy | 0.788 (82/104) | 0.700 to 0.856 |
| True positive rate (recall) | 0.865 (45/52) | 0.747 to 0.933 |
| False-positive rate | 0.288 (15/52) | 0.183 to 0.423 |
| Precision | 0.750 (45/60) | n/a |
| ROC AUC | 0.892 | 0.825 to 0.946 |
| EER | 0.173 | n/a |
| ECE (10 bins) | 0.088 | n/a |

Confusion matrix: TP 45, FP 15, TN 37, FN 7.
Targets: 85%+ accuracy and under 10% false positives. Result: NOT MET (accuracy 78.8%, upper CI 85.6%; FPR 28.8%, lower CI 18.3%, so the FPR target is missed even at the favourable end).
Per method (synthetic files scored >= 0.5, AUC against the 52 real files): Deepfakes 12/13 (0.919), Face2Face 12/13 (0.933), FaceSwap 9/13 (0.824), NeuralTextures 12/13 (0.891). FaceSwap is the weakest.
Score medians: real 0.309, synthetic 0.800. 15 of 52 real videos scored at or above 0.5.
Comparison with section 2 (same files, same threshold): accuracy 0.500 -> 0.788, FPR 1.000 -> 0.288, AUC 0.604 -> 0.892.

### Limits
- In-distribution: the model was trained on the same dataset, compression level (c23) and four manipulation methods it is tested on. Expect lower performance on other generators, compressions, cameras and real footage such as body-cam video. No such test has been run.
- The face detector is part of the pipeline; videos without a detectable face fail (none did here).
- n = 104, one benchmark run. The intervals are wide, and no threshold was tuned on this set. Moving the threshold was not tested.
- Video only; no audio. No DPS media. The calibration map is fitted on FF++ val-split videos and is not validated anywhere else.
- Not courtroom-ready and not a validated forensic method.

### Next
- Test on a second, unseen source of generated video before relying on these numbers.
- Choose any operating threshold on validation data, never on this set.
- Train and benchmark audio on ASVspoof.

## 4. Second-source test: Deep Fake Detection (DFD) subset (2026-11-22)

Purpose: check whether section 3 holds on data from a different part of the FaceForensics release. Both detectors were run once at the fixed 0.5 threshold, with no retraining, recalibration or threshold change.

### Dataset
- Source: Deep Fake Detection dataset, distributed in the FaceForensics++ download release (same access as section 2; server file list `misc/deepfake_detection_filenames.json`), compression c23. Fetched with `scripts/dfd_fetch.py`.
- Sample: n = 104, balanced: 52 real (label 0, `original_sequences/actors`, 25 distinct actors) and 52 synthetic (label 1, `manipulated_sequences/DeepFakeDetection`, 20 target and 20 source actors). Even-stride sample of the official lists (item i = list[int(i * len / 52)]); no scores used in selection.
- Manifest: `docs/benchmarks/dfd_c23_subset_manifest.csv`, SHA-256 `3f32f78cb3e2e10f40f9616bd115b2615d68b04a41878064933a1b2d84a14cff`. All files 1920 x 1080; none has an audio stream.
- Not used in any training, validation or calibration step.

### Results (fixed threshold 0.5; 0 failures for both detectors; same environment as section 3)

| Metric | Trained EfficientNet-B0 | 95% CI | Heuristic baseline | 95% CI |
|---|---|---|---|---|
| Accuracy | 0.644 (67/104) | 0.549 to 0.730 | 0.519 (54/104) | 0.424 to 0.613 |
| True positive rate | 0.942 (49/52) | 0.844 to 0.980 | 0.923 (48/52) | 0.818 to 0.970 |
| False-positive rate | 0.654 (34/52) | 0.518 to 0.768 | 0.885 (46/52) | 0.770 to 0.946 |
| ROC AUC | 0.807 | 0.721 to 0.887 | 0.543 | 0.437 to 0.651 |
| EER | 0.288 | n/a | 0.481 | n/a |
| ECE (10 bins) | 0.189 | n/a | 0.082 | n/a |

Confusion at 0.5: trained model TP 49, FP 34, TN 18, FN 3; baseline TP 48, FP 46, TN 6, FN 4.
Runs: trained model 89ed5dda-77d5-4cfd-8584-a60a5dc9af4f; baseline cbbca876-1961-4922-b4c5-e55246a4f7ea.
Targets (85%+ accuracy, under 10% false positives): NOT MET by either detector.

### Reading the result
- The model still ranks synthetic above real better than the heuristics do (AUC 0.807 vs 0.543), but it does not hold its section 3 performance on this source: accuracy fell from 0.788 to 0.644 and the false-positive rate rose from 0.288 to 0.654 (CIs do not overlap: FPR 0.183 to 0.423 vs 0.518 to 0.768).
- Most of the damage is at the fixed 0.5 operating point: real DFD videos score high (median real score 0.570, synthetic 0.817). The Platt map fitted on FF++ validation videos did not transfer (ECE 0.088 -> 0.189), so the scores cannot be read as probabilities on this kind of footage.
- Why was not diagnosed. Candidates, none tested: 1080p studio footage vs the lower-resolution YouTube footage in training, a different generator and a different background/lighting.
- No threshold or calibration change was made or tested on this set. Any operating point has to be chosen on separate validation data from the target footage.

### Limits
- DFD is from the same release family (same distribution server, same c23 compression and face-centred framing), so this is a milder test than genuinely independent data such as other generators or real body-cam video, which remain untested.
- n = 104, 25 real actors repeated across 52 videos, wide intervals, a single run per detector. Video only.
- Not courtroom-ready, not a validated forensic method.
## 5. Multi-source trained model (efficientnet_b3), one-shot test (2026-11-23)

### Training and selection (validation data only)
- Training data: identity-disjoint pool of FF++ (800 train/val videos), DFD split by actor (604) and RTFS-10k (1,400, uniformly re-encoded to remove codec shortcuts). 19,847 face crops, 8 frames per video, 224x224. Real and fake balanced within each source; robustness augmentation applied identically to both classes.
- Candidates: efficientnet_b0 (8 epochs) and efficientnet_b3 (10 epochs, gradient clipping, batch 32, lr 1e-4). Selection used pooled validation video AUC only: b0 0.9225, b3 0.9633. b3 was chosen; b0 was never run on a test set.
- Platt map and operating threshold fitted on pooled validation videos. Threshold 0.4833 (largest value keeping validation FPR at or below 10%). Validation at that threshold: accuracy 0.892, TPR 0.884, FPR 0.10 (n = 500 videos).
- Training notes: the first b3 attempt hit NaN logits at epoch 6; the script now clips gradients and guards non-finite scores, and b3 was retrained from scratch. A first mixed-b0 run hung with 8 data workers and was restarted with 4.

### Test results (each test set run once; 0 failures; 95% Wilson intervals, AUC bootstrap)
| Test set | n (real/fake) | Threshold | Accuracy | TPR | FPR | AUC |
|---|---|---|---|---|---|---|
| FF++ benchmark-104 (run 95757b8f) | 52/52 | 0.5 | 0.827 [0.743, 0.888] | 0.750 | 0.096 [0.042, 0.206] | 0.877 [0.806, 0.940] |
| FF++ benchmark-104 | 52/52 | val 0.483 | 0.837 [0.754, 0.895] | 0.769 | 0.096 | |
| RTFS-10k test (run 1e8d0a9b) | 100/100 | 0.5 and val 0.483 (identical) | 0.890 [0.839, 0.926] | 0.920 | 0.140 [0.085, 0.221] | 0.963 [0.940, 0.983] |
| DFD actor-split test (run 03d74e7b) | 52/52 | 0.5 and val 0.483 (identical) | 0.962 [0.905, 0.985] | 0.962 | 0.038 [0.011, 0.130] | 0.984 [0.960, 1.000] |

Targets (85%+ accuracy, under 10% false positives):
- FF++ benchmark-104: accuracy 0.827 at 0.5 and 0.837 at the validation threshold, below 85%. FPR 9.6% meets the target, but the interval (4.2% to 20.6%) is wide.
- RTFS-10k test: accuracy 0.890 meets 85%. FPR 14.0% does not meet 10%.
- DFD actor-split test: both targets met (0.962 accuracy, 3.8% FPR).
- Not met on every set, so the overall targets are NOT met. No threshold, test set or manipulation was tuned to change this.

### Reading the result
- The multi-source model is far better than the section 3 and 4 model on DFD (FPR 0.654 earlier vs 0.038 now), but the earlier DFD test and this one are not comparable: the new model trained on DFD actors, so this is in-distribution generalization to unseen actors, not a new generator.
- Hardest source is FF++ (validation AUC 0.92, test AUC 0.877). RTFS has the best ranking but too many false positives at the validation threshold.
- Run records: runs/b3_ffpp104.json, runs/b3_rtfs_test.json, runs/b3_dfd_test.json (each is a directory holding the run record).

### Limits
- Each test set is drawn from a source also present in training (disjoint identities or actors), so none is independent data such as other generators or real body-cam video, which remain untested.
- n = 104 to 200 per set, wide intervals, a single run per set. Video only.
- The heuristic baseline was not re-run on the RTFS and DFD-split test sets.
- Scores remain `uncalibrated_poc_score` for the harness; the Platt map is validation-fitted and does not make them probabilities on new footage. Not courtroom-ready, not a validated forensic method.

### Addendum: larger candidate (efficientnet_b4, 2026-11-23)
- efficientnet_b4 was trained on the same pooled data on an AWS g5.xlarge (NVIDIA A10G, 12 epochs, batch 32, lr 1e-4, about 14 minutes). The crops (derived from FF++, DFD and RTFS-10k) were stored in a private S3 bucket only for this run; no videos were uploaded.
- Validation only: pooled video AUC 0.950 (b3: 0.963); at its validation threshold of 0.5209, accuracy 0.884 and FPR 0.10 (b3: 0.892 and 0.10). Per-source validation AUC: DFD 0.966, FF++ 0.896, RTFS-10k 0.978.
- b4 was NOT selected and was NOT run on any test set. The b3 results above stand as the single reported configuration.
- Run log: runs/train_mixed_b4_aws.log; weights: models/mixed_b4.pt (not used).

## 6. Larger training set, efficientnet_b3 v2 (2026-11-24)

### What changed (training data only)
- More train-side videos were added; val and test were not touched. RTFS-10k train grew from 500 to 1,100 real/fake pairs (all 1,112 clips under the 6 MB limit; the limit was not changed because it would change the val/test candidate lists). FF++ train grew from 150 to 300 official-split train pairs (benchmark identities still excluded).
- Checks run before training: RTFS val (200) and test (200) video lists and FF++ val (200) are identical to the first run; the RTFS test manifest equals the labels test rows; zero identity overlap between RTFS train and val/test; zero id overlap between the FF++ benchmark and FF++ train/val. DFD data is unchanged.
- Training crops: 31,228 train crops (was 15,898), 8 frames per video, no test crops. Same recipe as section 5 (efficientnet_b3, 12 epochs, batch 32, lr 1e-4, gradient clipping), trained on an AWS g5.xlarge.

### Selection (validation only)
- Pooled val video AUC 0.978 for v2 vs 0.963 for the section 5 model. At the validation threshold (0.3632, val FPR at most 10%): accuracy 0.922, TPR 0.944, FPR 0.10 (n = 500 videos; section 5 model: 0.892, 0.884, 0.10).
- v2 was selected over the section 5 model on validation AUC. Disclosure: v2 is the second configuration evaluated on these three test sets (the section 5 model was evaluated first), so the results below are not a fully blind single look.

### Test results (0 failures; Wilson 95% intervals; AUC bootstrap)
| Test set | n (real/fake) | Threshold | Accuracy | TPR | FPR | AUC |
|---|---|---|---|---|---|---|
| FF++ benchmark-104 (run 59cda0d0) | 52/52 | 0.5 and val 0.363 (identical) | 0.885 [0.809, 0.933] | 0.865 | 0.096 [0.042, 0.206] | 0.953 [0.915, 0.983] |
| RTFS-10k test (run 90222d52) | 100/100 | 0.5 | 0.935 [0.892, 0.962] | 0.950 | 0.080 [0.041, 0.150] | 0.987 [0.975, 0.995] |
| RTFS-10k test | 100/100 | val 0.363 | 0.915 [0.868, 0.946] | 0.950 | 0.120 [0.070, 0.198] | |
| DFD actor-split test (run d1c97c2e) | 52/52 | 0.5 | 0.942 [0.880, 0.973] | 0.962 | 0.077 [0.030, 0.182] | 0.983 [0.959, 1.000] |
| DFD actor-split test | 52/52 | val 0.363 | 0.933 [0.868, 0.967] | 0.962 | 0.096 [0.042, 0.206] | |

Targets (85%+ accuracy, under 10% false positives), point estimates:
- At the fixed 0.5 threshold, all three sets meet both targets. The false-positive intervals are wide (upper bounds 15% to 21%), so under 10% is not established with confidence on any set.
- At the validation-chosen threshold 0.363, FF++ and DFD meet both targets; RTFS meets accuracy but its FPR is 12.0%.
- Per-video AUC rose on every set versus section 5 (FF++ 0.877 to 0.953; RTFS 0.963 to 0.987; DFD 0.984 to 0.983).

### Heuristic baseline on the same new test sets (video-baseline, threshold 0.5)
- RTFS-10k test: accuracy 0.485 [0.417, 0.554], FPR 0.840, AUC 0.471, EER 0.520 (run 5bf579eb).
- DFD actor-split test: accuracy 0.510 [0.415, 0.604], FPR 0.865, AUC 0.507, EER 0.462 (run 7467a847).
- The heuristic baseline is at chance on both sets.

### Limits
- Every test set comes from a source also in training (disjoint identities or actors). None is independent data such as other generators, other compression pipelines or real body-cam video; those remain untested, and performance on them is unknown.
- n is 104 to 200 per set, one run per set, video only, face-centred 8-frame crops.
- Scores remain uncalibrated_poc_score for the harness. The Platt map was fitted on validation videos and does not make them probabilities on new footage. Not courtroom-ready, not a validated forensic method.
- Run records: runs/b3v2_ffpp104.json, runs/b3v2_rtfs_test.json, runs/b3v2_dfd_test.json, runs/baseline_rtfs.json, runs/baseline_dfd.json (each a directory holding the run record). Weights: models/mixed_b3v2.pt.

## 7. Independent-footage test: SDFVD (2026-11-24)

### Dataset
- SDFVD (Small-scale Deepfake Forgery Video Dataset, Mendeley Data, DOI 10.17632/bcmkfgct2s.1, CC BY 4.0). 53 real videos (Pexels stock footage) and 53 fake videos made with the Remaker AI face-swap service; about 3.4 s each, 720p. Downloaded programmatically (SDFVD.zip, SHA-256 734a101f...e50d95a5 verified). Manifest: docs/benchmarks/sdfvd_manifest.csv.
- Independent of everything the model trained on: different source footage, different subjects and a different generator from FF++, DFD and RTFS-10k. Used for nothing before this run (it was listed as "not used" in the protocol on 2026-11-22 only because the download then failed).
- Shortcut check: real and fake share codec (mpeg4), frame sizes (1280x720, 1280x674, 404x720, 378x720), frame rate (30) and duration; median bitrate 3,542 kbps real vs 2,925 kbps fake with overlapping ranges. No re-encoding was applied, so this is the model on footage as supplied.
- Selection rules unchanged: model chosen on validation data only (section 6); no threshold, model or manipulation was tuned using this set; one run per detector.

### Results (0 failures; Wilson 95% intervals; AUC bootstrap)
| Detector | Threshold | Accuracy | TPR | FPR | AUC | EER |
|---|---|---|---|---|---|---|
| efficientnet_b3 v2 (run 3db46434) | 0.5 | 0.717 [0.625, 0.794] | 0.906 | 0.472 [0.344, 0.603] | 0.826 [0.745, 0.898] | 0.283 |
| efficientnet_b3 v2 | val 0.363 | 0.670 [0.576, 0.752] | 0.943 | 0.604 [0.469, 0.724] | | |
| heuristic video-baseline (run 7db09afd) | 0.5 | 0.500 [0.406, 0.594] | | 0.868 | 0.462 [0.351, 0.573] | 0.528 |

Confusion at 0.5 for the trained model: TP 48, FP 25, TN 28, FN 5.

Targets (85%+ accuracy, under 10% false positives): NOT MET on independent footage (accuracy 0.717, FPR 0.472).

### Reading the result
- The in-distribution results in sections 5 and 6 do not carry over. Accuracy falls from 0.89 to 0.94 on the in-distribution sets to 0.72 here, and the false-positive rate from 0.08 to 0.47.
- The model still ranks fakes above reals better than chance (AUC 0.826 vs 0.462 for the heuristic baseline), and it catches most fakes (TPR 0.91). The failure is mostly real stock-footage videos being scored as fake, so at the fixed 0.5 threshold it over-flags. The validation-chosen threshold (0.363) is worse here, not better.
- Cause not diagnosed. Candidates, none tested: stock footage lighting and framing unlike the training sources, a face-swap generator absent from training, and the short clips (about 3.4 s) giving the 8-frame sampler less to work with.
- No threshold was changed on this set. Any operating point for footage like this has to be chosen on separate validation data from that kind of footage, not on this test set.

### Limits
- n = 106 (53/53), one dataset, one generator, one run per detector; the intervals are wide.
- This is the only test of independent footage so far. Real body-cam or phone video, other generators and other compression pipelines remain untested.
- Not courtroom-ready, not a validated forensic method; scores remain uncalibrated_poc_score for the harness.
- Run records: runs/b3v2_sdfvd.json, runs/baseline_sdfvd.json (each a directory holding the run record).

## 8. Why SDFVD fails: diagnosis (2026-11-24)

SDFVD is now **development data** (it was diagnosed on), so it can no longer serve as an untouched test. A final claim needs a fresh independent set.

Findings:
- No simple property explains the b3v2 failure. Face size, brightness, sharpness, clip length and resolution do not separate the errors (scripts/diag_sdfvd.py, runs/diag_sdfvd.csv).
- Codec (mpeg4 vs H.264) is a partial, secondary factor (runs/diag_b3v2_sdfvd_h264.json).
- The main cause is cross-generator / cross-source overfitting. The CNN learned the artifacts of FF++, DFD and RTFS-10k, and these do not transfer to Remaker-style swaps.

Frozen CLIP ViT-L/14 + logistic regression, leave-one-source-out (scripts/clip_features.py, scripts/loso_clip.py; SDFVD never used for training):
- SDFVD: AUC 0.899, acc 0.830, FPR 0.132 at the fixed 0.5 threshold (FPR target of <10% NOT met).
- Weaker in-distribution (val acc about 0.81) and on the other held-out folds (acc about 0.70-0.73).

Status: neither model meets 85% accuracy and <10% FPR on independent data. No guarantee for "any new data" is possible. Next: CNN leave-one-source-out runs (scripts/train_mixed.py --exclude), a CNN+CLIP ensemble, and evaluation on a fresh independent set. Threshold stays fixed at 0.5; selection uses validation data only.

## 9. Leave-one-source-out (LOSO) and the multi-layer CLIP head (2026-11-24)

All numbers are **measured**. Videos are scored per video (mean of frame scores). Wilson 95% intervals shown for FPR.

### 9.1 LOSO: how well each model scores a source it never trained on
Held-out source is never used for training, layer/C selection or calibration. Fixed 0.5 decision rule. CLIP rows: frozen CLIP ViT-L/14; layer subset and C chosen on the other sources' validation videos only (scripts/clip_ml_loso.py, scripts/ensemble_ml_loso.py).

| Held-out source | n (real/fake) | CNN (EffNet-B3) AUC / acc / FPR | CLIP last layer AUC / acc / FPR | CLIP mid layers AUC / acc / FPR | CNN+CLIP mid, equal weight AUC / acc / FPR |
|---|---|---|---|---|---|
| FF++ | 700/700 | 0.657 / 0.600 / 0.197 | 0.755 / 0.696 / 0.264 | 0.780 / 0.653 / 0.044 | 0.751 / 0.645 / 0.084 |
| DFD | 250/250 | 0.810 / 0.700 / 0.468 | n/a | 0.929 / 0.844 / 0.052 | 0.917 / 0.854 / 0.112 |
| RTFS-10k | 1200/1200 | 0.731 / 0.628 / 0.082 | 0.807 / 0.710 / 0.158 | 0.910 / 0.823 / 0.123 | 0.895 / 0.773 / 0.057 |
| SDFVD (development) | 53/53 | n/a | 0.899 / 0.830 / 0.132 | 0.966 / 0.915 / 0.057 | n/a |

Reading: the fine-tuned CNN overfits its training generators. Frozen CLIP generalizes better, and intermediate layers (12/16/20) generalize better than the last layer. The CNN+CLIP ensemble did not beat CLIP alone and was **not selected**. No held-out source except SDFVD and DFD reaches 85% accuracy with FPR below 10% (FF++ held-out accuracy is 0.65; RTFS-10k held-out FPR is 0.12). SDFVD is development data and was used to motivate trying CLIP, so its numbers are not an untouched test; n=106.

### 9.2 Selected configuration and one-time test results
Selected: frozen CLIP ViT-L/14, CLS tokens of layers 12/16/20, logistic head trained on FF++ + DFD + RTFS-10k train crops (models/clip_ml_head.npz). Layer subset (L12+16+20), C=1000, Platt scaling and threshold 0.2968 (largest value keeping pooled validation real-FPR at or below 10%) were all chosen on the 500 pooled validation videos (val AUC 0.983). The CNN b3v2 had val AUC 0.978; the CLIP head was chosen on its much stronger LOSO evidence.

Each test set was scored **once** with this configuration (`scripts/run_clip_benchmark.py`, run records in `runs/clipml_*`). This is the **third configuration** evaluated on these test sets (after b3 and b3v2); the earlier tuning decisions were made on validation data, but the count of configurations seen on the test sets is three.

| Test set | n | Fixed 0.5: acc [95% CI] / TPR / FPR [95% CI] | Val threshold 0.297: acc / FPR [CI] | AUC [CI] |
|---|---|---|---|---|
| FF++ c23 (104) | 52/52 | 0.933 [0.868, 0.967] / 0.904 / 0.038 [0.011, 0.130] | 0.923 / 0.096 [0.042, 0.206] | 0.987 [0.969, 0.998] |
| DFD actor split | 52/52 | 0.962 [0.905, 0.985] / 0.942 / 0.019 [0.003, 0.101] | 0.923 / 0.096 [0.042, 0.206] | 0.988 [0.971, 0.999] |
| RTFS-10k test | 100/100 | 0.935 [0.892, 0.962] / 0.960 / 0.090 [0.048, 0.162] | 0.930 / 0.110 [0.063, 0.186] | 0.990 [0.981, 0.997] |
| SDFVD (development, not a test) | 53/53 | 0.906 [0.835, 0.948] / 0.887 / 0.075 [0.030, 0.179] | 0.906 / 0.113 [0.053, 0.226] | 0.966 [0.930, 0.992] |

Point estimates meet 85% accuracy and FPR below 10% at the fixed 0.5. The FPR confidence intervals on these small sets reach 10% or above (upper bounds 0.101 to 0.162), so FPR below 10% is **not established**. The val-chosen threshold gives FPR 0.096 to 0.110 on these sets, so it also does not clearly meet the target. These are in-distribution sources (same generators as training) except SDFVD.

### 9.3 What is not shown
- Accuracy of 85% with FPR below 10% on a **fresh independent source** is not demonstrated. SDFVD is development data. LOSO results for FF++ and RTFS-10k miss the target. A truly independent set is still needed (see audit item 6).
- No audio results yet (ASVspoof run in progress).

## 10. Independent test: Celeb-DF v2 official test set (2026-11-25)

Celeb-DF v2 was not used for training, layer or C selection, calibration or threshold choice; `docs/benchmarks/split_ids/disjointness_check.json` finds 0 paths or file names shared with any training or validation list. The section 9.2 configuration was run **once** (`scripts/run_clip_benchmark.py`; record `docs/benchmarks/runs/ca4b7509-4f13-4d17-8add-60017ece7bae.json`, output `runs/celebdf_clip.out`). Figures below were recomputed from the 518 per-video scores with `deeptrace.benchmark.metrics` and match the record.

| Test set | n (real/fake) | Fixed 0.5: acc [95% CI] / TPR / FPR [95% CI] | Val threshold 0.297: acc / FPR [CI] | AUC [CI] / EER |
|---|---|---|---|---|
| Celeb-DF v2 official test | 178/340 | 0.730 [0.690, 0.766] / 0.956 / **0.702 [0.631, 0.765]** | 0.718 / 0.770 [0.703, 0.825] | 0.822 [0.784, 0.859] / 0.259 |

Result: targets **not met**. The model still ranks most fakes above most reals (AUC 0.822), but at the fixed 0.5 it flags 125 of 178 real videos. The Platt map and threshold fitted on FF++/DFD/RTFS-10k validation videos do not transfer to Celeb-DF footage, so on unfamiliar footage a score at or above 0.5 is weak evidence on its own. No threshold was or will be tuned on this set; a different operating point would need its own validation data first.

Reports now show this result first in their known-error-rates section and state it in plain words in Tier 1 whenever the video model set the result.

## 11. Audio: ASVspoof 2019 LA and an out-of-domain check (2026-11-25)

Model: frozen wav2vec2 XLS-R 300M, layer 6 hidden states mean+std pooled over 4 s clips, logistic head (`scripts/audio_asvspoof.py`); layer set and regularisation chosen on LA dev, the operating threshold on LA dev, and LA eval (attacks A07-A19, none seen in training) scored once. In the pipeline as `backend/audio_trained.py` with the head in `models/audio_w2v2_head.npz`; provenance and results in `models/audio_w2v2_head.cfg.json`. The head reproduces all 96,081 stored dev/eval scores to 1e-5; the figures below were recomputed with `deeptrace.benchmark.metrics`.

| Test set | n (bona fide/spoof) | Fixed 0.5: acc [95% CI] / TPR / FPR [95% CI] | EER |
|---|---|---|---|
| ASVspoof 2019 LA eval | 7,355/63,882 | 0.9974 [0.9970, 0.9977] / 0.9973 / 0.0016 [0.0009, 0.0028] | 0.0019 |
| Out-of-domain check (sanity check, not a validation) | 73/24 | 0.959 [0.899, 0.984] / 1.000 / 0.055 [0.022, 0.133] | n/a |

The out-of-domain check used 73 LibriSpeech clips (read audiobook speech from a different corpus and microphones) and 24 macOS `say` text-to-speech clips. Not tested: body-cam, phone-call or noisy field audio, and modern voice-cloning systems. The dev threshold for 10% FPR (0.0037) is not used as an inconclusive band; it would mark most recordings outside ASVspoof.

**Codec check (2026-11-25).** The same kind of clips (30 real LibriSpeech, 12 macOS TTS) re-encoded with ffmpeg; fixed 0.5:

| Encoding | Real flagged (FPR) [95% CI] | Synthetic flagged (TPR) |
|---|---|---|
| WAV (PCM) | 0/30 (0.0%) [0.0, 11.4] | 12/12 |
| AAC 128k | 0/30 (0.0%) [0.0, 11.4] | 12/12 |
| MP3 128k | **20/30 (66.7%) [48.8, 80.8]** | 12/12 |
| MP3 64k | **18/30 (60.0%) [42.3, 75.4]** | 12/12 |

MP3 encoding alone makes the model flag most real speech; ASVspoof training audio is uncompressed FLAC. Until the head is retrained with codec-augmented audio, the pipeline marks MP3 sources unreliable (`backend/audio_trained.py`): the audio score is reported but does not set the result, and on its own it can reach "inconclusive" but never "flagged". `docs/format-matrix.md` shows the effect per container.

**MP3-augmented refit (2026-11-26).** Following `docs/audio-codec-protocol.md` (written before the run), the head was refit on an AWS g5.xlarge (job `audio_codec-20261126T010536Z`, commit 1d44455) with an MP3 copy of every LA train and dev utterance; regularisation 1e-4 was chosen on dev (clean + MP3, EER 0.001); LA eval was scored once. The codec check ran through `backend/audio_trained.py` on the same instance (fp16) for both heads.

| Fixed 0.5 | Previous head | MP3-augmented head |
|---|---|---|
| LA eval clean (n=71,237): acc / FPR [95% CI] | 0.9974 / 0.0016 [0.0009, 0.0028] | 0.9952 / 0.0027 [0.0018, 0.0042] |
| LA eval as MP3 64k/128k (n=71,237): acc / FPR [CI] | not measured | 0.9973 / 0.0033 [0.0022, 0.0049] |
| Codec check, real flagged as WAV / AAC / MP3 128k / MP3 64k (of 30) | 0 / 1 / 21 / 22 | 1 / 3 / 4 / 4 |
| Codec check, synthetic flagged (of 12, every format) | 12 | 12 |

Per protocol rule 6 the MP3 false-positive rate is now comparable to clean audio (LA eval 0.33% vs 0.27%; codec check 4/30 vs 1/30 and 3/30), so the MP3 "unreliable" rule was removed. The cost is a small rise in clean false positives on LA eval (0.16% to 0.27%). The previous head's figures on this GPU differ slightly from the earlier CPU run (MP3 21/30 and 22/30 vs 20/30 and 18/30), from fp16 vs fp32 and ffmpeg versions. Outside ASVspoof the evidence remains small: 3-13% of real clips flagged depending on format, with intervals reaching 17-30%.

