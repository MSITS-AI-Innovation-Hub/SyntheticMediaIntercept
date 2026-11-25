"""LOSO with multi-layer frozen CLIP features (layers 8,12,16,20,24).

For each held-out source H: choose the layer subset and C by validation AUC on the
OTHER sources' val videos only, fit on their train crops, then score H once.
SDFVD (development data) is never used for training or selection; it is scored as
one more held-out source. Reports AUC, acc, FPR (Wilson CI) at fixed 0.5 and at the
val-chosen threshold (val real FPR <= 10%).

The printed report is also written as JSON (default docs/benchmarks/clip_ml_loso.json,
change with --out), with the SHA-256 of the feature file and the library versions.
"""
import argparse, hashlib, json, math, subprocess, sys
from datetime import datetime, timezone
from pathlib import Path
import numpy as np
import sklearn
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parents[1]
ap = argparse.ArgumentParser()
ap.add_argument("--out", type=Path, default=ROOT / "docs/benchmarks/clip_ml_loso.json")
args = ap.parse_args()
FEATS = ROOT / "data/processed/clip_feats_ml.npz"
d = np.load(FEATS, allow_pickle=True)
F = d["feats"].astype(np.float32); n_layers = 5
blocks = [F[:, i * 1024:(i + 1) * 1024] for i in range(n_layers)]
blocks = [b / np.linalg.norm(b, axis=1, keepdims=True) for b in blocks]
y, ds, sp, vid = d["label"], d["dataset"], d["split"], d["video"]
SRC = ["FF++", "DFD", "RTFS-10k", "SDFVD"]
SUBSETS = {"L8": [0], "L12": [1], "L16": [2], "L20": [3], "L24": [4], "L12+16+20": [1, 2, 3], "all5": [0, 1, 2, 3, 4]}


def wilson(k, n, z=1.96):
    p = k / n; dn = 1 + z * z / n; c = (p + z * z / (2 * n)) / dn
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / dn
    return c - h, c + h


def feats(ls):
    return np.concatenate([blocks[i] for i in ls], 1) / math.sqrt(len(ls))


def video_scores(X, mask, w, b):
    s = X[mask] @ w + b; v = vid[mask]; yy = y[mask]
    u, inv = np.unique(v, return_inverse=True)
    sc = np.bincount(inv, s) / np.bincount(inv); lab = np.zeros(len(u), int); lab[inv] = yy
    return sc, lab


def fit(X, mask, C):
    w = np.zeros(mask.sum()); dd, yy = ds[mask], y[mask]
    for s in np.unique(dd):
        for l in (0, 1):
            m = (dd == s) & (yy == l)
            if m.any(): w[m] = 1.0 / m.sum()
    w *= len(w) / w.sum()
    lr = LogisticRegression(C=C, max_iter=3000); lr.fit(X[mask], yy, sample_weight=w)
    return lr.coef_[0], float(lr.intercept_[0])


def stats(sc, lab, thr):
    p = sc > thr; nr = int((lab == 0).sum()); nf = int((lab == 1).sum()); fp = int((p & (lab == 0)).sum())
    tp = int((p & (lab == 1)).sum()); lo, hi = wilson(fp, nr)
    return dict(threshold=float(thr), n_real=nr, n_fake=nf, accuracy=float((p == lab).mean()),
                false_positives=fp, fpr=fp / nr, fpr_wilson95=[lo, hi], true_positives=tp, tpr=tp / nf)


def report(s):
    return f"acc {s['accuracy']:.3f} FPR {s['fpr']:.3f} [{s['fpr_wilson95'][0]:.3f},{s['fpr_wilson95'][1]:.3f}] TPR {s['tpr']:.3f}"


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


results = []
for H in SRC:
    tr = [s for s in SRC if s not in (H, "SDFVD")]
    tm = np.isin(ds, tr) & (sp == "train"); vm = np.isin(ds, tr) & (sp == "val")
    best = None
    for name, ls in SUBSETS.items():
        X = feats(ls)
        for C in (0.3, 1, 10, 100, 1000):
            w, b = fit(X, tm, C); sc, lab = video_scores(X, vm, w, b); a = roc_auc_score(lab, sc)
            if best is None or a > best[0]: best = (a, name, ls, C, w, b)
    a, name, ls, C, w, b = best
    X = feats(ls)
    sc, lab = video_scores(X, vm, w, b)
    r = np.sort(sc[lab == 0])[::-1]; thr = float(np.nextafter(r[int(0.10 * len(r))], np.inf))
    hs, hl = video_scores(X, ds == H, w, b)
    auc = roc_auc_score(hl, hs); fixed = stats(hs, hl, 0.0); valthr = stats(hs, hl, thr)
    print(f"\nheld-out {H} | train {'+'.join(tr)} | chosen {name} C={C} (val AUC {a:.3f}) | n={len(hl)}")
    print(f"  AUC {auc:.3f} | fixed 0.5: {report(fixed)}")
    print(f"           | val thr: {report(valthr)}")
    results.append(dict(held_out=H, development_data=(H == "SDFVD"), train_sources=tr, chosen_layers=name,
                        layer_indices=ls, C=C, val_auc=float(a), n_videos=int(len(hl)), auc=float(auc),
                        fixed_0_5=fixed, val_chosen_threshold=valthr))

try:
    commit = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
except OSError:
    commit = ""
args.out.parent.mkdir(parents=True, exist_ok=True)
args.out.write_text(json.dumps(dict(
    script="scripts/clip_ml_loso.py", generated_utc=datetime.now(timezone.utc).isoformat(timespec="seconds"),
    git_commit=commit, features_file="data/processed/clip_feats_ml.npz", features_sha256=sha256(FEATS),
    versions=dict(numpy=np.__version__, scikit_learn=sklearn.__version__, python=sys.version.split()[0]),
    method="video score = mean crop logit; layer subset and C chosen by val AUC on the other sources; "
           "val-chosen threshold = val real FPR <= 10%; 'fixed_0_5' uses logit > 0",
    results=results), indent=2) + "\n", encoding="utf-8", newline="\n")
print("\nwrote", args.out)
