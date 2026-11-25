"""LOSO with multi-layer frozen CLIP features (layers 8,12,16,20,24).

For each held-out source H: choose the layer subset and C by validation AUC on the
OTHER sources' val videos only, fit on their train crops, then score H once.
SDFVD (development data) is never used for training or selection; it is scored as
one more held-out source. Reports AUC, acc, FPR (Wilson CI) at fixed 0.5 and at the
val-chosen threshold (val real FPR <= 10%).
"""
import math, sys
from pathlib import Path
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parents[1]
d = np.load(ROOT / "data/processed/clip_feats_ml.npz", allow_pickle=True)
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


def report(sc, lab, thr):
    p = sc > thr; nr = int((lab == 0).sum()); fp = int((p & (lab == 0)).sum())
    lo, hi = wilson(fp, nr)
    return f"acc {(p == lab).mean():.3f} FPR {fp / nr:.3f} [{lo:.3f},{hi:.3f}] TPR {(p & (lab == 1)).sum() / (lab == 1).sum():.3f}"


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
    print(f"\nheld-out {H} | train {'+'.join(tr)} | chosen {name} C={C} (val AUC {a:.3f}) | n={len(hl)}")
    print(f"  AUC {roc_auc_score(hl, hs):.3f} | fixed 0.5: {report(hs, hl, 0.0)}")
    print(f"           | val thr: {report(hs, hl, thr)}")
