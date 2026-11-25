"""Multi-process face-crop extraction for train/val only (test crops are never made).
Reads one or more labels.csv (ours: path,label,method,dataset,split,group; FF++ train
labels: path,label,method,target_id,source_id,split). Saves 256 px PNG crops."""
import argparse, csv, sys
from multiprocessing import Pool
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import cv2
cv2.setNumThreads(1)
from deeptrace_face import FaceCropper
_fc = None

def work(job):
    global _fc
    root, r, out, frames = job
    if _fc is None:
        _fc = FaceCropper(size=256, margin=1.3)
    crops = _fc.crops(Path(root) / r["path"], frames)
    rows = []
    for k, img in enumerate(crops):
        rel = f"{r['dataset']}/{r['split']}/{r['label']}/{Path(r['path']).stem}_f{k}.png"
        p = Path(out) / rel; p.parent.mkdir(parents=True, exist_ok=True); cv2.imwrite(str(p), img)
        rows.append((rel, r["label"], r["method"], r["dataset"], r["split"], f"{r['dataset']}:{r['path']}", r["group"]))
    return rows, len(crops) == 0

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--roots", nargs="+", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--frames", type=int, default=8); ap.add_argument("--procs", type=int, default=10)
    a = ap.parse_args()
    jobs = []
    for root in a.roots:
        for r in csv.DictReader(open(root / "labels.csv", newline="", encoding="utf-8")):
            if "dataset" not in r:
                r["dataset"], r["group"] = "FF++", r["source_id"]
            if r["split"] in ("train", "val"):
                jobs.append((str(root), r, str(a.out), a.frames))
    print("videos:", len(jobs), flush=True)
    a.out.mkdir(parents=True, exist_ok=True)
    out_rows, nof = [], 0
    with Pool(a.procs) as pool:
        for n, (rows, none) in enumerate(pool.imap(work, jobs, chunksize=4), 1):
            out_rows += rows; nof += none
            if n % 100 == 0: print(f"  {n}/{len(jobs)} videos, {len(out_rows)} crops, {nof} with no face", flush=True)
    header = ["crop", "label", "method", "dataset", "split", "video", "group"]
    done = {r[3] for r in out_rows}
    keep = []
    if (a.out / "crops.csv").exists():       # merge: keep other datasets already extracted
        keep = [list(r.values()) for r in csv.DictReader(open(a.out / "crops.csv", newline="", encoding="utf-8")) if r["dataset"] not in done]
    with open(a.out / "crops.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(header); w.writerows(keep); w.writerows(out_rows)
    print(f"done: {len(out_rows)} crops, {nof} videos with no usable face")
