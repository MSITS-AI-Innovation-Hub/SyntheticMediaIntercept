"""Fetch a balanced, stride-sampled subset of the Deep Fake Detection (DFD)
dataset from the FaceForensics server (covered by the same FF++ access), c23
videos. Deterministic: item i is list[int(i * len / n)]. No detector scores used.
Writes <out>/manifest.csv (path,label,method,target_id,source_id,dataset,compression,selection)."""
import argparse, csv, json, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

BASE = "http://kaldir.vc.in.tum.de/faceforensics/v3/"

def fetch(url, dest: Path):
    if dest.exists() and dest.stat().st_size > 0:
        return
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_suffix(".part")
    for _ in range(3):
        try:
            urllib.request.urlretrieve(url, tmp); tmp.replace(dest); return
        except Exception as e:
            err = e
    raise RuntimeError(f"{url}: {err}")

ap = argparse.ArgumentParser()
ap.add_argument("--n", type=int, default=52)
ap.add_argument("--comp", default="c23")
ap.add_argument("--out", type=Path, required=True)
a = ap.parse_args()
d = json.load(urllib.request.urlopen(BASE + "misc/deepfake_detection_filenames.json"))
pick = lambda lst: [lst[int(i * len(lst) / a.n)] for i in range(a.n)]
jobs, rows = [], []
for name in pick(d["actors"]):
    rel = f"original_sequences/actors/{a.comp}/videos/{name}.mp4"
    jobs.append((BASE + rel, a.out / rel)); rows.append((rel, 0, "dfd_original", "", name.split("__")[0]))
for name in pick(d["DeepFakesDetection"]):
    rel = f"manipulated_sequences/DeepFakeDetection/{a.comp}/videos/{name}.mp4"
    t, s = name.split("__")[0].split("_")
    jobs.append((BASE + rel, a.out / rel)); rows.append((rel, 1, "DeepFakeDetection", t, s))
print(f"downloading {len(jobs)} videos to {a.out}", flush=True)
with ThreadPoolExecutor(4) as ex:
    for k, _ in enumerate(ex.map(lambda j: fetch(*j), jobs), 1):
        if k % 20 == 0: print(f"  {k}/{len(jobs)}", flush=True)
with open(a.out / "manifest.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(["path", "label", "method", "target_id", "source_id", "dataset", "compression", "selection"])
    for rel, lab, m, t, s in rows:
        w.writerow([rel, lab, m, t, s, "DeepFakeDetection (FF++ release)", a.comp, "even-stride sample of official file list"])
print("wrote", a.out / "manifest.csv", len(rows), "rows")
