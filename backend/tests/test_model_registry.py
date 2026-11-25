"""models/registry.json lists the model files with their SHA-256. Check them against the files.

Files kept in git must be present and match. Weights kept only in S3 are checked when a local
copy exists and skipped otherwise.
"""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REGISTRY = json.loads((ROOT / "models" / "registry.json").read_text(encoding="utf-8"))
FILES = [(name, f) for name, e in REGISTRY.items() for f in e.get("files", [])]


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_registry_has_the_video_models():
    for name in ("video_clip_ml_head", "video_cnn_efficientnet_b3_b3v2",
                 "video_cnn_efficientnet_b0_ffpp", "face_detector_yunet"):
        assert REGISTRY[name]["files"], name


def test_files_in_git_exist_and_match_their_hash():
    checked = 0
    for name, f in FILES:
        if f["in_git"]:
            p = ROOT / f["path"]
            assert p.exists(), f"{name}: {f['path']} is listed as in git but is missing"
            assert sha256(p) == f["sha256"], f"{name}: {f['path']} does not match its registry hash"
            checked += 1
    assert checked >= 4


def test_local_copies_of_s3_weights_match_when_present():
    for name, f in FILES:
        p = ROOT / f["path"]
        if not f["in_git"] and p.exists():
            assert sha256(p) == f["sha256"], f"{name}: {f['path']} differs from the registered weights"


def test_s3_entries_have_a_uri():
    for name, f in FILES:
        if not f["in_git"]:
            assert f["s3"]["uri"].startswith("s3://"), name
