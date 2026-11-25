"""Add the video and face-detector models to models/registry.json.

For each model it records the file hashes and sizes, where the file lives (git, or S3 for
weights too large for git), the backbone revision and the lists it was trained on. Entries for
other models in the registry (audio, scoring, baselines) are left as they are.

  python scripts/build_model_registry.py              hash the local files and update the registry
  python scripts/build_model_registry.py --verify-s3  also download each S3 copy and compare its SHA-256
                                                      with the local file (needs the AWS CLI and read access)
"""
import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTRY = ROOT / "models/registry.json"
BUCKET = "deeptrace-123456789012-artifacts"  # the artifacts bucket used by deploy/deploy_demo.py
CLIP_BACKBONE = "openai/clip-vit-large-patch14@32bd64288804d66eefd0ccbe215aa642df71cc41"  # backend/video_clip.py

# path -> S3 key, for weights that are not in git.
S3_KEYS = {
    "models/mixed_b3v2.pt": "train/out2/mixed_b3v2.pt",
    "models/effnet_b0_ffpp.pt": "week5-2026-11-21/models/effnet_b0_ffpp.pt",
}

MODELS = {
    "video_clip_ml_head": dict(
        status="trained_ffpp_dfd_rtfs10k", backbone=CLIP_BACKBONE,
        files=["models/clip_ml_head.npz", "models/clip_ml_head.cfg.json"],
        training_lists="docs/benchmarks/split_ids/ (ffpp, dfd, rtfs10k train and val)",
        evaluation_record="docs/benchmarks/clip_ml_loso.json"),
    "video_cnn_efficientnet_b3_b3v2": dict(
        status="trained_ffpp_dfd_rtfs10k", arch_from="models/mixed_b3v2.cfg.json",
        files=["models/mixed_b3v2.pt", "models/mixed_b3v2.cfg.json"],
        training_lists="docs/benchmarks/split_ids/ (ffpp, dfd, rtfs10k train and val)"),
    "video_cnn_efficientnet_b0_ffpp": dict(
        status="trained_ffpp", arch="efficientnet_b0",
        files=["models/effnet_b0_ffpp.pt", "models/effnet_b0_ffpp.platt.json"],
        training_lists="docs/benchmarks/split_ids/ffpp_effnet_b0_train.txt and ffpp_effnet_b0_val.txt"),
    "face_detector_yunet": dict(
        status="third_party_pretrained", source="OpenCV Zoo, face_detection_yunet_2023mar.onnx",
        license="MIT (OpenCV Zoo)", files=["models/face_detection_yunet_2023mar.onnx"]),
}


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def tracked(rel):
    r = subprocess.run(["git", "-C", str(ROOT), "ls-files", "--error-unmatch", rel], capture_output=True)
    return r.returncode == 0


def s3_check(rel, local_hash):
    key = S3_KEYS[rel]
    with tempfile.TemporaryDirectory() as tmp:
        dst = Path(tmp) / "obj"
        subprocess.run(["aws", "s3", "cp", f"s3://{BUCKET}/{key}", str(dst), "--only-show-errors"], check=True)
        got = sha256(dst)
    return dict(uri=f"s3://{BUCKET}/{key}", sha256_of_s3_copy=got, matches_local=(got == local_hash))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--verify-s3", action="store_true")
    args = ap.parse_args()
    reg = json.loads(REGISTRY.read_text(encoding="utf-8"))
    failed = False
    for name, spec in MODELS.items():
        entry = {k: v for k, v in spec.items() if k not in ("files", "arch_from")}
        if "arch_from" in spec:
            entry["arch"] = json.loads((ROOT / spec["arch_from"]).read_text())["arch"]
        entry["files"] = []
        for rel in spec["files"]:
            p = ROOT / rel
            f = dict(path=rel, sha256=sha256(p), size_bytes=p.stat().st_size, in_git=tracked(rel))
            if rel in S3_KEYS:
                f["s3"] = dict(uri=f"s3://{BUCKET}/{S3_KEYS[rel]}")
                if args.verify_s3:
                    f["s3"] = s3_check(rel, f["sha256"])
                    failed |= not f["s3"]["matches_local"]
                    print(rel, "S3 copy matches local:", f["s3"]["matches_local"])
            entry["files"].append(f)
        reg[name] = entry
    REGISTRY.write_text(json.dumps(reg, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    print("wrote", REGISTRY.relative_to(ROOT), "with", ", ".join(MODELS))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
