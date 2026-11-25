"""Diagnostic: why does the model over-flag independent real footage? Joins per-video scores
(from a run record) with video and face properties, and compares SDFVD with training sources.
Diagnosis only; nothing here changes a model, threshold or test set."""
import csv, json, sys, glob
from pathlib import Path
import cv2, numpy as np
sys.path.insert(0, "scripts")
from deeptrace_face import YUNET_PATH
cv2.setNumThreads(2)
det = cv2.FaceDetectorYN.create(str(YUNET_PATH), "", (320, 320), 0.7, 0.3, 5000)

def props(path, n=8):
    cap = cv2.VideoCapture(str(path)); total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    W, H = int(cap.get(3)), int(cap.get(4)); fps = cap.get(cv2.CAP_PROP_FPS) or 0
    side, frac, sharp, bright, nf = [], [], [], [], 0
    for i in np.linspace(0, max(total - 1, 0), n).astype(int):
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(i)); ok, fr = cap.read()
        if not ok: continue
        det.setInputSize((fr.shape[1], fr.shape[0])); _, f = det.detect(fr)
        if f is None or len(f) == 0: continue
        nf += 1; x, y, bw, bh = f[np.argmax(f[:, 2] * f[:, 3])][:4]; s = max(bw, bh)
        side.append(s); frac.append(s / min(fr.shape[:2]))
        x0, y0 = max(int(x), 0), max(int(y), 0); face = fr[y0:int(y + bh), x0:int(x + bw)]
        if face.size == 0: continue
        g = cv2.cvtColor(cv2.resize(face, (128, 128)), cv2.COLOR_BGR2GRAY)
        sharp.append(cv2.Laplacian(g, cv2.CV_64F).var()); bright.append(g.mean())
    cap.release(); m = lambda a: float(np.mean(a)) if a else float("nan")
    return dict(W=W, H=H, fps=round(fps, 1), dur=round(total / fps, 1) if fps else 0, faces=nf,
                face_px=m(side), face_frac=m(frac), sharp=m(sharp), bright=m(bright))

def auc(pos, neg):
    pos, neg = np.array(pos), np.array(neg)
    return float((pos[:, None] > neg[None, :]).mean() + 0.5 * (pos[:, None] == neg[None, :]).mean())

# 1. SDFVD: scores + properties
rec = json.load(open(next(Path("runs/b3v2_sdfvd.json").rglob("*.json")), encoding="utf-8"))
rows = []
for it in rec["items"]:
    p = props(Path("data/raw/sdfvd") / it["path"]); p.update(label=it["label"], score=it["score"], path=it["path"]); rows.append(p)
with open("runs/diag_sdfvd.csv", "w", newline="") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
R = [r for r in rows if r["label"] == 0]; F = [r for r in rows if r["label"] == 1]
print("SDFVD scores: real median %.3f  fake median %.3f | real >0.5: %d/%d  fake >0.5: %d/%d" % (
    np.median([r["score"] for r in R]), np.median([r["score"] for r in F]),
    sum(r["score"] > .5 for r in R), len(R), sum(r["score"] > .5 for r in F), len(F)))
print("\nWithin real SDFVD videos: Spearman-like (rank corr) of score with each property")
def rank(a): return np.argsort(np.argsort(a))
for k in ("face_px", "face_frac", "sharp", "bright", "dur", "H", "W", "faces"):
    v = np.array([r[k] for r in R], float); s = np.array([r["score"] for r in R]); ok = ~np.isnan(v)
    print("  %-10s rho=%.2f" % (k, np.corrcoef(rank(v[ok]), rank(s[ok]))[0, 1]))
print("\nFalse-positive rate at 0.5 by group (real videos)")
for name, fn in (("portrait (W<H)", lambda r: r["W"] < r["H"]), ("landscape", lambda r: r["W"] >= r["H"]),
                 ("small face (<25% of short side)", lambda r: r["face_frac"] < .25), ("large face (>=25%)", lambda r: r["face_frac"] >= .25),
                 ("dark (bright<90)", lambda r: r["bright"] < 90), ("bright", lambda r: r["bright"] >= 90)):
    g = [r for r in R if fn(r)]
    if g: print("  %-34s n=%2d  FPR=%.2f  median score=%.2f" % (name, len(g), np.mean([r["score"] > .5 for r in g]), np.median([r["score"] for r in g])))

# 2. Training sources: same properties on a sample (real videos only)
print("\nProperty medians, real videos by source (face_px = face side in source pixels)")
def sample(paths, k=40):
    paths = sorted(paths); step = max(1, len(paths) // k); return [props(p) for p in paths[::step][:k]]
src = {}
src["SDFVD real"] = [r for r in R]
src["RTFS real"] = sample(glob.glob("data/raw/rtfs/train/real/*.mp4"))
src["FF++ real"] = sample(glob.glob("data/raw/ffpp_train/original_sequences/youtube/c23/videos/*.mp4"))
src["DFD real"] = sample([p for p in glob.glob("data/raw/dfd_split/original_sequences/actors/c23/videos/*.mp4")])
for n, g in src.items():
    md = lambda k: float(np.nanmedian([r[k] for r in g])) if g else float("nan")
    print("  %-11s n=%3d  size=%4.0fx%-4.0f face_px=%5.0f face_frac=%.2f sharp=%6.0f bright=%5.0f dur=%4.1f faces/8=%.1f" % (
        n, len(g), md("W"), md("H"), md("face_px"), md("face_frac"), md("sharp"), md("bright"), md("dur"), md("faces")))
