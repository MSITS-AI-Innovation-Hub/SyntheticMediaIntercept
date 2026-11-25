"""Actor-disjoint DFD train/val/test fetch (protocol: docs/week5-evaluation-protocol.md).
Test actors 03,08,13,18,23,28; val 02,07,12,17,22; train = the rest. A fake is in a
partition only if BOTH its actors are. Even-stride sample of the sorted candidate list.
Files in the earlier dev manifest (data/raw/dfd/manifest.csv) are excluded from TEST."""
import argparse, csv, json, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
BASE = "http://kaldir.vc.in.tum.de/faceforensics/v3/"
TEST = {"03", "08", "13", "18", "23", "28"}; VAL = {"02", "07", "12", "17", "22"}
part = lambda a: "test" if a in TEST else "val" if a in VAL else "train"

def fetch(url, dest):
    if dest.exists() and dest.stat().st_size > 0: return
    dest.parent.mkdir(parents=True, exist_ok=True); tmp = dest.with_suffix(".part")
    for _ in range(3):
        try: urllib.request.urlretrieve(url, tmp); tmp.replace(dest); return
        except Exception as e: err = e
    raise RuntimeError(f"{url}: {err}")

ap = argparse.ArgumentParser()
ap.add_argument("--out", type=Path, required=True); ap.add_argument("--dev", type=Path)
ap.add_argument("--n-train", type=int, default=300); ap.add_argument("--n-val", type=int, default=50)
ap.add_argument("--n-test", type=int, default=52); ap.add_argument("--comp", default="c23")
a = ap.parse_args()
dev = set()
if a.dev and a.dev.exists():
    dev = {Path(r["path"]).stem for r in csv.DictReader(open(a.dev, newline="", encoding="utf-8-sig"))}
d = json.load(urllib.request.urlopen(BASE + "misc/deepfake_detection_filenames.json"))
cand = {s: {"real": [], "fake": []} for s in ("train", "val", "test")}
for n in sorted(d["actors"]): cand[part(n[:2])]["real"].append(n)
for n in sorted(d["DeepFakesDetection"]):
    t, s = n.split("__")[0].split("_")
    if part(t) == part(s): cand[part(t)]["fake"].append(n)
want = {"train": a.n_train, "val": a.n_val, "test": a.n_test}
pick = lambda l, k: [l[int(i * len(l) / k)] for i in range(k)] if len(l) >= k else None
jobs, rows = [], []
for s, k in want.items():
    r, f = cand[s]["real"], cand[s]["fake"]
    if s == "test": r = [x for x in r if x not in dev]; f = [x for x in f if x not in dev]
    print(s, "candidates real", len(r), "fake", len(f), "want", k, flush=True)
    rp, fp = pick(r, k), pick(f, k)
    if rp is None or fp is None: raise SystemExit(f"not enough {s} candidates")
    for n in rp:
        rel = f"original_sequences/actors/{a.comp}/videos/{n}.mp4"
        jobs.append((BASE + rel, a.out / rel)); rows.append((rel, 0, "dfd_original", "DFD", s, n[:2]))
    for n in fp:
        rel = f"manipulated_sequences/DeepFakeDetection/{a.comp}/videos/{n}.mp4"
        jobs.append((BASE + rel, a.out / rel)); rows.append((rel, 1, "DeepFakeDetection", "DFD", s, n[:5]))
print("downloading", len(jobs), flush=True)
with ThreadPoolExecutor(6) as ex:
    for k, _ in enumerate(ex.map(lambda j: fetch(*j), jobs), 1):
        if k % 50 == 0: print(f"  {k}/{len(jobs)}", flush=True)
a.out.mkdir(parents=True, exist_ok=True)
with open(a.out / "labels.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f); w.writerow(["path", "label", "method", "dataset", "split", "group"]); w.writerows(rows)
print("wrote labels.csv", len(rows))
