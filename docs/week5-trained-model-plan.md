# Week 5 plan: smallest trained replacement for the video baseline (executed 2026-11-21; results in week5-status.md, section 3)

> **Historical document.** Kept as written on 2026-11-21. For the current state see the README, `docs/week5-status.md` and `docs/proposal-gap-audit.md`.

Why: the heuristic baseline scored AUC 0.604 / EER 0.462 on the FF++ c23 subset (docs/week5-status.md). A learned frame classifier on face crops is the smallest change that can plausibly do better. FF++ is a well-studied dataset where learned image classifiers do far better in-distribution; expect lower numbers with this small subset and worse on generators not in FF++. Nothing below is measured on this machine yet.

## Model
- `timm` `efficientnet_b0` (ImageNet-pretrained, about 5.3M parameters). Binary head, one logit.
- Input: 224 x 224 RGB face crop. Face found with OpenCV YuNet (`cv2.FaceDetectorYN`, `face_detection_yunet_2023mar.onnx` from opencv_zoo), box expanded 1.3x to a square. If no face is found, skip the frame.
- Video score: mean of per-frame probabilities over 8 evenly spaced frames, then a fitted calibration map.
- Memory: batch 32 with fp16 autocast, expected to fit well inside 8 GB (estimate, not measured). Drop to 16 if it does not.

## Data (no overlap with the benchmark)
- Official splits: `https://raw.githubusercontent.com/ondyari/FaceForensics/master/dataset/splits/{train,val,test}.json` (360 / 70 / 70 pairs).
- Exclude every ID in `docs/benchmarks/ffpp_c23_subset_manifest.csv` (columns `source_id`, `target_id`): 52 identities, 32 in train, 10 in val, 10 in test. Train and val use only other IDs. The 104-video manifest stays the held-out test set.
- Train: 300 real + 300 fake (75 per method) from the train split. Val: 100 real + 100 fake (25 per method) from the val split. At c23 this is about 1 GB (measured from 140 files = 233 MB, about 1.7 MB each).
- The stock downloader takes the first N files only, which are the benchmark IDs, so fetch by ID. URL pattern from the downloader: `http://kaldir.vc.in.tum.de/faceforensics/v3/original_sequences/youtube/c23/videos/<id>.mp4` and `.../manipulated_sequences/<Method>/c23/videos/<a>_<b>.mp4` (both pair orders exist).
- Cache crops as PNG (not JPEG, which would add its own artifacts).

## Training
- AdamW, lr 1e-4, weight decay 1e-2, cosine schedule, 5 epochs, BCE loss, all layers trainable.
- Augmentation: horizontal flip and mild brightness/contrast only. No resize or JPEG augmentation.
- Select the epoch on val AUC. Do not look at the benchmark set during training.
- Calibration: fit Platt scaling (logistic regression on the val logits). Evaluate with the same fixed threshold 0.5 on the calibrated probability. Report calibration curve and ECE on the benchmark set.

## Commands (scripts below are to be written; they are not in the repo yet)
```
# env (Windows, in a venv; confirm the torch wheel for Python 3.13 / your CUDA first)
pip install torch torchvision --index-url https://download.pytorch.org/whl/cu124
pip install timm opencv-python scikit-learn pillow tqdm

python -c "import torch; print(torch.cuda.is_available(), torch.cuda.get_device_name(0))"

python scripts/ffpp_fetch_ids.py --splits train val --exclude docs/benchmarks/ffpp_c23_subset_manifest.csv --n-train 300 --n-val 100 --comp c23 --out data/raw/ffpp_train
python scripts/extract_faces.py --root data/raw/ffpp_train --frames 8 --size 224 --margin 1.3 --out data/processed/ffpp_faces
python scripts/train_effnet.py --data data/processed/ffpp_faces --epochs 5 --batch-size 32 --lr 1e-4 --amp --out models/effnet_b0_ffpp.pt
python scripts/calibrate_platt.py --model models/effnet_b0_ffpp.pt --data data/processed/ffpp_faces --split val --out models/effnet_b0_ffpp_platt.json

# register as a Detector (backend/deeptrace/detectors/effnet_ffpp.py), then the same harness:
cd backend
python -m deeptrace.benchmark.runner --manifest ..\data\raw\ffpp_dl\manifest.csv --detector effnet-ffpp --dataset-name ffpp_c23_subset --out ..\runs
```

## Caveats
- Trained on FF++ methods only. It can look good here and fail on other generators (the PoC target is DPS media). Test on a second source before any claim.
- Per-file scores should stay `uncalibrated_poc_score` in reports until the calibration map is fitted, documented and validated on data not used for fitting.
- No audio coverage: FF++ has none. Audio needs ASVspoof and its own model.
