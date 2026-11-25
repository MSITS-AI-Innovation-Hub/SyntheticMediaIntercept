"""RTFS-10k (Hugging Face key0303/rtfs-10k, CC BY-SA 4.0) fetch + uniform re-encode
(protocol: docs/week5-evaluation-protocol.md). Split by YouTube id: int(sha1(id),16)%10
-> 0 test, 1 val, else train. A fake always follows its target clip. Clips <= --max-kb.
One fake per real clip, alternating inswapper/uniface. Real and fake are both re-encoded
with the same ffmpeg setting (H.264 CRF 23, max height 720, no audio)."""
import argparse, csv, hashlib, subprocess, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
H = "https://huggingface.co/datasets/key0303/rtfs-10k/resolve/main/"

def fetch(url, dest):
    if dest.exists() and dest.stat().st_size > 0: return
    dest.parent.mkdir(parents=True, exist_ok=True); tmp = dest.with_suffix(".part")
    for _ in range(3):
        try:
            urllib.request.urlretrieve(url, tmp); tmp.replace(dest); return
        except Exception as e: err = e
    raise RuntimeError(f"{url}: {err}")

def reencode(src, dst, ffmpeg):
    if dst.exists() and dst.stat().st_size > 0: return
    dst.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([ffmpeg, "-v", "error", "-y", "-i", str(src), "-an", "-c:v", "libx264", "-crf", "23",
                    "-preset", "veryfast", "-vf", "scale=-2:'min(720,ih)'", "-pix_fmt", "yuv420p", str(dst)],
                   check=True, timeout=300)

def job(x, raw, out, ffmpeg):
    url, rel_raw, rel_out = x
    fetch(url, raw / rel_raw); reencode(raw / rel_raw, out / rel_out, ffmpeg)

ap = argparse.ArgumentParser()
ap.add_argument("--raw", type=Path, required=True); ap.add_argument("--out", type=Path, required=True)
ap.add_argument("--ffmpeg", default="ffmpeg"); ap.add_argument("--max-kb", type=float, default=6000)
ap.add_argument("--n-train", type=int, default=500); ap.add_argument("--n-val", type=int, default=100)
ap.add_argument("--n-test", type=int, default=100)
a = ap.parse_args()
a.raw.mkdir(parents=True, exist_ok=True)
for f in ("videos.csv", "inswapper.csv", "uniface.csv"): fetch(H + f, a.raw / f)
rd = lambda f: list(csv.DictReader(open(a.raw / f, newline="", encoding="utf-8-sig")))
vids = rd("videos.csv")
fakes = {}
for g in ("inswapper", "uniface"):
    for r in rd(g + ".csv"):
        if r["success"].strip().lower() == "true": fakes.setdefault((r["video"], g), []).append(r["filename"])
bucket = lambda yid: int(hashlib.sha1(yid.encode()).hexdigest(), 16) % 10
split = lambda yid: "test" if bucket(yid) == 0 else "val" if bucket(yid) == 1 else "train"
cand = {"train": [], "val": [], "test": []}
for v in sorted(vids, key=lambda r: r["filename"]):
    if float(v["size"]) <= a.max_kb and ((v["filename"], "inswapper") in fakes or (v["filename"], "uniface") in fakes):
        cand[split(v["id"])].append(v)
want = {"train": a.n_train, "val": a.n_val, "test": a.n_test}
jobs, rows = [], []
for s, k in want.items():
    c = cand[s]; print(s, "candidate real clips", len(c), "want", k, flush=True)
    if len(c) < k: raise SystemExit(f"not enough {s} clips")
    for i in range(k):
        v = c[int(i * len(c) / k)]; fn = v["filename"]
        gens = ["inswapper", "uniface"] if i % 2 == 0 else ["uniface", "inswapper"]
        g = next(x for x in gens if (fn, x) in fakes); ffn = sorted(fakes[(fn, g)])[0]
        jobs.append((H + "original_videos/" + fn, f"original_videos/{fn}", f"{s}/real/{fn}"))
        rows.append((f"{s}/real/{fn}", 0, "rtfs_original", "RTFS-10k", s, v["id"]))
        jobs.append((H + f"{g}/{ffn}", f"{g}/{ffn}", f"{s}/fake/{ffn}"))
        rows.append((f"{s}/fake/{ffn}", 1, g, "RTFS-10k", s, v["id"]))
print("jobs", len(jobs), flush=True)
with ThreadPoolExecutor(6) as ex:
    for k, _ in enumerate(ex.map(lambda x: job(x, a.raw, a.out, a.ffmpeg), jobs), 1):
        if k % 100 == 0: print(f"  {k}/{len(jobs)}", flush=True)
with open(a.out / "labels.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f); w.writerow(["path", "label", "method", "dataset", "split", "group"]); w.writerows(rows)
print("wrote labels.csv", len(rows))
