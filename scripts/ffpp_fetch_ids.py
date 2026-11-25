"""Fetch FF++ train/val videos by ID from the official splits, excluding every
identity used in the benchmark manifest. Uses the same server paths as the
official faceforensics_download_v4.py (--server EU2), c23 videos only.
Selection is deterministic (split-file order); no model scores are involved.

Per split with P pairs (a, b):
  real : originals a and b                         -> 2P videos
  fake : pair i gives a_b with METHODS[i % 4] and b_a with METHODS[(i+1) % 4]
         -> 2P videos, P/2 per method
Writes <out>/labels.csv (path,label,method,target_id,source_id,split).
"""
import argparse, csv, json, sys, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BASE = "http://kaldir.vc.in.tum.de/faceforensics/v3/"
SPLITS = "https://raw.githubusercontent.com/ondyari/FaceForensics/master/dataset/splits/{}.json"
METHODS = ["Deepfakes", "Face2Face", "FaceSwap", "NeuralTextures"]

def fetch(url, dest: Path):
    if dest.exists() and dest.stat().st_size > 0:
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".part")
    for attempt in range(3):
        try:
            urllib.request.urlretrieve(url, tmp)
            tmp.replace(dest)
            return
        except Exception as e:
            err = e
    raise RuntimeError(f"{url}: {err}")

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--exclude", type=Path, required=True, help="benchmark manifest csv")
    ap.add_argument("--n-train-pairs", type=int, default=150)
    ap.add_argument("--n-val-pairs", type=int, default=50)
    ap.add_argument("--comp", default="c23")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()

    excl = set()
    for r in csv.DictReader(open(a.exclude, newline="", encoding="utf-8-sig")):
        excl.add(r["source_id"])
        if r.get("target_id"):
            excl.add(r["target_id"])
    print(f"excluding {len(excl)} benchmark identities")

    jobs, rows = [], []
    for split, npairs in (("train", a.n_train_pairs), ("val", a.n_val_pairs)):
        pairs = json.load(urllib.request.urlopen(SPLITS.format(split)))
        pairs = [p for p in pairs if p[0] not in excl and p[1] not in excl][:npairs]
        if len(pairs) < npairs:
            sys.exit(f"{split}: only {len(pairs)} pairs available after exclusion")
        for i, (x, y) in enumerate(pairs):
            for vid in (x, y):
                rel = f"{split}/real/{vid}.mp4"
                jobs.append((f"{BASE}original_sequences/youtube/{a.comp}/videos/{vid}.mp4", a.out / rel))
                rows.append((rel, 0, "original", "", vid, split))
            for name, m in ((f"{x}_{y}", METHODS[i % 4]), (f"{y}_{x}", METHODS[(i + 1) % 4])):
                rel = f"{split}/fake/{m}_{name}.mp4"
                jobs.append((f"{BASE}manipulated_sequences/{m}/{a.comp}/videos/{name}.mp4", a.out / rel))
                t, s = name.split("_")
                rows.append((rel, 1, m, t, s, split))
    print(f"downloading {len(jobs)} videos to {a.out}")
    with ThreadPoolExecutor(4) as ex:
        for k, _ in enumerate(ex.map(lambda j: fetch(*j), jobs), 1):
            if k % 50 == 0:
                print(f"  {k}/{len(jobs)}", flush=True)
    a.out.mkdir(parents=True, exist_ok=True)
    with open(a.out / "labels.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["path", "label", "method", "target_id", "source_id", "split"])
        w.writerows(rows)
    print("done; labels.csv rows:", len(rows))

if __name__ == "__main__":
    main()
