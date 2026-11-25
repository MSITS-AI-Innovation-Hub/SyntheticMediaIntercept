"""Build a balanced real-vs-synthetic benchmark manifest from a FaceForensics++
download made with faceforensics_download_v4.py.

Expected layout under --root (what the download script creates):
  original_sequences/youtube/<comp>/videos/*.mp4          -> label 0 (real)
  manipulated_sequences/<Method>/<comp>/videos/*.mp4      -> label 1 (synthetic)

Selection is deterministic: filenames sorted, first k taken per class/method.
Nothing is chosen using detector scores. Paths in the manifest are relative to
the manifest's own directory (that is how deeptrace.benchmark.runner resolves them).
Usage: python scripts/build_ffpp_manifest.py --root data/raw/ffpp --comp c40
"""
import argparse
import csv
import sys
from pathlib import Path

METHODS = ["Deepfakes", "Face2Face", "FaceSwap", "NeuralTextures"]


def videos(d: Path) -> list[Path]:
    return sorted(d.glob("*.mp4")) if d.is_dir() else []


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", required=True, type=Path)
    ap.add_argument("--comp", default="c40")
    ap.add_argument("--n-real", type=int, default=52)
    ap.add_argument("--n-fake", type=int, default=0, help="default: same as --n-real")
    ap.add_argument("--out", type=Path, help="default: <root>/manifest.csv")
    a = ap.parse_args()
    root = a.root.resolve()
    out = (a.out or root / "manifest.csv").resolve()
    n_fake = a.n_fake or a.n_real

    real = videos(root / "original_sequences" / "youtube" / a.comp / "videos")
    per_method = {m: videos(root / "manipulated_sequences" / m / a.comp / "videos") for m in METHODS}
    present = [m for m in METHODS if per_method[m]]
    if len(real) < a.n_real or not present:
        print(f"not enough data: {len(real)} real, methods present: {present}", file=sys.stderr)
        return 1
    base, extra = divmod(n_fake, len(present))
    quota = {m: base + (1 if i < extra else 0) for i, m in enumerate(present)}
    short = {m: (len(per_method[m]), q) for m, q in quota.items() if len(per_method[m]) < q}
    if short:
        print(f"methods with too few videos (have, need): {short}", file=sys.stderr)
        return 1

    rows = []
    for p in real[: a.n_real]:
        rows.append((p, 0, "original", "", p.stem))
    for m in present:
        for p in per_method[m][: quota[m]]:
            tgt, _, src = p.stem.partition("_")
            rows.append((p, 1, m, tgt, src))

    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["path", "label", "method", "target_id", "source_id",
                    "dataset", "compression", "selection"])
        for p, label, method, tgt, src in rows:
            rel = p.relative_to(out.parent).as_posix()
            w.writerow([rel, label, method, tgt, src, "FaceForensics++",
                        a.comp, "sorted-filename-first-k; not the official split"])
    n1 = sum(r[1] for r in rows)
    print(f"wrote {out}: {len(rows)} rows, {len(rows) - n1} real, {n1} synthetic")
    print("synthetic per method:", {m: quota[m] for m in present})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
