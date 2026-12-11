# Data notes

This repository does not include real data. Any included datasets are placeholder samples or illustrative only.

## What was used

No Mississippi Department of Public Safety (DPS) media, and no real case media of any kind, was used to build or test the PoC. All training and testing used public research datasets, downloaded by the team from their owners. DPS-style conditions (body camera, phone, CCTV) were **simulated** by degrading public clips (lower resolution, heavy compression, motion blur, low light with noise, lower frame rate, telephone band, room echo, added noise).

| Dataset | Stream | Used for | Owner / terms |
|---|---|---|---|
| FaceForensics++ (c23 subset) | Video | Training, validation, test | Dataset owners' terms (research access request). Not redistributed here. |
| DFD (Deepfake Detection Dataset, split) | Video | Training, validation, test | As above. |
| RTFS-10k | Video | Training, validation, test | As above. |
| SDFVD | Video | Development set, demo clips | CC BY 4.0 as stated by the team's demo-pack notes; verify before reuse. |
| Celeb-DF v2 | Video | Independent test only | Dataset owners' terms (access request). |
| ASVspoof 2019 LA | Audio | Training, test | Dataset owners' terms. |
| ASVspoof 2021 LA and DF | Audio | Post-freeze tests | Dataset owners' terms. |
| In-the-Wild | Audio | Training speakers, test speakers | Dataset owners' terms. |
| LibriSpeech | Audio | Small codec check, demo clips | CC BY 4.0; verify before reuse. |

The team did not independently confirm that each dataset's terms allow redistribution of trained model heads or of file lists. Hub review is requested before publication (see `handoff.md`).

## What this repository contains instead of data

- `data/raw/` and `data/processed/` hold only `.gitkeep` placeholders. Dataset files, face crops, feature caches and media are git-ignored.
- `docs/benchmarks/split_ids/`: lists of file identifiers for each train, validation and test split, plus `disjointness_check.json`. Identifiers only, no media.
- `docs/benchmarks/*_manifest.csv`: dataset-relative file paths with labels and the rule used to select them (schema: `path,label,method,target_id,source_id,dataset,compression,selection`). No media.
- `docs/benchmarks/runs/`: run records and logs with per-file scores keyed by dataset file path. Scores only, no media.
- `models/`: three small trained files (two logistic heads and the YuNet face detector). Hashes are in `models/registry.json`.
- `demos/screenshots/`: screenshots of the web interface. Frames showing dataset faces were removed or cropped out.

## Schema notes

- Manifest label: `0` real, `1` fake. Scores are in 0 to 1; 0.5 is the fixed flag line for the trained models, and 0.30 to 0.50 is the inconclusive band shown on reports.
- A report folder `reports/<sha256[:12]>/` holds `report.json` (versioned schema), `report.md`, `report.html`, `audit.jsonl`, and `previous/` for earlier reports of the same file.
- Scores are ranking scores. They are not probabilities that a file is fake.

## Data quality concerns

- Labels come from the dataset owners and were not re-checked.
- Real clips in the training sources are mostly clean, well-lit footage, which is why the video model does worse on compressed, blurred or dark footage and on unseen sources.
- For voice, the "real" speech in each corpus was recorded differently, and the model partly learned the recording style. Real speech from other corpora is flagged far more often (see `docs/validation-statement.md`).
- The FaceForensics++ and DFD manifests are subsets chosen by a stated rule (sorted file names, not the official split) and are not a random sample.

## Third-party models

| Model | Role | License (verify before reuse) |
|---|---|---|
| OpenAI CLIP ViT-L/14 (`openai/clip-vit-large-patch14`) | Frozen video backbone, downloaded at run time | See the model card |
| Meta wav2vec2 XLS-R 300M (`facebook/wav2vec2-xls-r-300m`) | Frozen audio backbone, downloaded at run time | See the model card |
| YuNet 2023mar (OpenCV Zoo) | Face detector, included in `models/` | MIT (per `models/registry.json`) |
| EfficientNet (timm) | Optional fallback video model | Checkpoints are not included |
