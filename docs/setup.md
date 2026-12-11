# Setup

This PoC is **local-only** and **partially reproducible without data**. You can install it, run the tests, analyse your own files and read every recorded result without any dataset. Re-running the benchmarks needs the public datasets listed in [data-notes.md](data-notes.md), which are not included.

## Prerequisites

| Need | Notes |
|---|---|
| Python 3.10 or newer | CI runs 3.10, 3.12 and 3.13. 3.12 is the documented runtime. |
| `ffmpeg` and `ffprobe` on the PATH | Used to probe and decode media and to make browser-playable viewing copies. |
| Internet on first model use | The CLIP and wav2vec2 backbones are downloaded from Hugging Face (pinned revisions in `models/registry.json`). |
| Optional: `torch`, `transformers`, `opencv-python`, `timm` | Needed for the trained models. Without them the pipeline runs on heuristic baselines and each report says so. |
| Optional: a GPU | Not needed to run the service. Training and large benchmark runs used GPUs. |
| No cloud account | None is needed. The AWS scripts in `deploy/` are retired. |

## Install

```bash
git clone https://github.com/MSITS-AI-Innovation-Hub/SyntheticMediaIntercept.git
cd SyntheticMediaIntercept
python -m venv .venv
source .venv/bin/activate                  # Windows: .venv\Scripts\activate
pip install -e "backend[dev]"              # core package, web service, test tools
pip install torch transformers opencv-python timm    # optional trained models
```

## Configure

```bash
cp .env.example .env     # then edit; the app reads environment variables, so export them or load .env with your shell
```

Minimum for the web service: `DEEPTRACE_USERS` (a user and a password hash from `python -m backend.app --hash`) and `DEEPTRACE_SESSION_SECRET`. For plain `http://localhost` use set `DEEPTRACE_COOKIE_SECURE=0`. Every variable is described in `.env.example`.

## Run

```bash
python -m backend.cli /path/to/media.mp4        # one file; writes reports/<sha256[:12]>/
python -m backend.app                           # web service on http://127.0.0.1:8000 (host and port: DEEPTRACE_HOST, DEEPTRACE_PORT)
```

## Verify the install

```bash
(cd backend && python -m pytest -q -rs)         # unit tests
python tests/test_pipeline.py                   # pipeline smoke test
python tests/test_web.py                        # sign-in, upload, report, audit end to end
```

Some tests skip when optional packages are missing (for example the web tests without `httpx`). Install `backend[dev]` to run them all.

## Known setup limitations

- Never upload real case media to a copy of this PoC. It has one login realm, no per-user case separation and no malware scanning.
- The first run of a trained model downloads large backbones and is slow; later runs use the cache (`HF_HOME`).
- Dark footage often produces no scorable face, so video reports say "no face found" rather than a score.
- `scripts/face_signals.py` needs a MediaPipe face-landmarker file that is not included (set `FACE_LANDMARKER_MODEL`); those signals are not used in scoring.
- `scripts/local_demo.py`, `scripts/demo_pack.py`, `scripts/rehearse_demo.mjs` and everything in `deploy/` target the retired cloud demo and will not work without it.
- Paths in the older run records under `docs/benchmarks/runs/` come from the team's Windows laptop and AWS instances; they are kept as records, not as commands to repeat.
