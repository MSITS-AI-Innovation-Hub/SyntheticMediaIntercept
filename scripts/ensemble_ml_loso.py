"""LOSO: CNN (EfficientNet-B3) vs multi-layer CLIP head vs equal-weight ensemble.

CLIP layer subset and C are chosen on the OTHER sources' val videos only. The ensemble
has no fitted weights: mean of the two log-odds, decision at the fixed 0.5. The held-out
source is never used for training, selection or calibration. CNN log-odds = Platt(coef*logit+intercept)
from that fold's own validation fit."""
import json, math
from pathlib import Path
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parents[1]
d = np.load(ROOT / "data/processed/clip_feats_ml.npz", allow_pickle=True)
F = d["feats"].astype(np.float32)
blocks = [F[:, i * 1024:(i + 1) * 1024] for i in range(5)]
blocks = [b / np.linalg.norm(b, axis=1, keepdims=True) for b in blocks]
y, ds, sp, vid = d["label"], d["dataset"], d["split"], d["video"]
SRC = ["FF++", "DFD", "RTFS-10k"]; NAME = {"FF++": "ffpp", "DFD": "dfd", "RTFS-10k": "rtfs"}
SUBSETS = {"L8": [0], "L12": [1], "L16": [2], "L20": [3], "L24": [4], "L12+16+20": [1, 2, 3], "all5": [0, 1, 2, 3, 4]}
feats = lambda ls: np.concatenate([blocks[i] for i in ls], 1) / math.sqrt(len(ls))


def wilson(k, n, z=1.96):
    p = k / n; dn = 1 + z * z / n; c = (p + z * z / (2 * n)) / dn
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / dn
    return c - h, c + h


def vscores(X, mask, w, b):
    s = X[mask] @ w + b; v = vid[mask]; yy = y[mask]
    u, inv = np.unique(v, return_inverse=True)
    sc = np.bincount(inv, s) / np.bincount(inv); lab = np.zeros(len(u), int); lab[inv] = yy
    return u, sc, lab


def fit(X, mask, C):
    w = np.zeros(mask.sum()); dd, yy = ds[mask], y[mask]
    for s in np.unique(dd):
        for l in (0, 1):
            m = (dd == s) & (yy == l)
            if m.any(): w[m] = 1.0 / m.sum()
    w *= len(w) / w.sum()
    lr = LogisticRegression(C=C, max_iter=3000); lr.fit(X[mask], yy, sample_weight=w)
    return lr.coef_[0], float(lr.intercept_[0])


def line(name, lab, lo):
    pred = lo >= 0; nr = int((lab == 0).sum()); fp = int((pred & (lab == 0)).sum()); a, b = wilson(fp, nr)
    return (f"  {name:9s} AUC {roc_auc_score(lab, lo):.3f}  acc {(pred == lab).mean():.3f}  "
            f"FPR {fp / nr:.3f} [{a:.3f},{b:.3f}]  TPR {(pred & (lab == 1)).sum() / (lab == 1).sum():.3f}")


for H in SRC:
    f = ROOT / "runs/loso_cnn" / f"loso_{NAME[H]}.heldout.json"
    if not f.exists():
        print(f"\n{H}: CNN fold missing"); continue
    tr = [s for s in SRC if s != H]
    tm = np.isin(ds, tr) & (sp == "train"); vm = np.isin(ds, tr) & (sp == "val")
    best = None
    for name, ls in SUBSETS.items():
        X = feats(ls)
        for C in (0.3, 1, 10, 100, 1000):
            w, b = fit(X, tm, C); _, sc, lab = vscores(X, vm, w, b); a = roc_auc_score(lab, sc)
            if best is None or a > best[0]: best = (a, name, ls, C, w, b)
    a, name, ls, C, w, b = best
    u, csc, clab = vscores(feats(ls), ds == H, w, b)
    cnn = json.load(open(f))
    cmap = dict(zip(cnn["videos"], np.array(cnn["logit"], float) * cnn["coef"] + cnn["intercept"]))
    keep = [i for i, v in enumerate(u) if v in cmap]
    u, csc, clab = u[keep], csc[keep], clab[keep]; nn = np.array([cmap[v] for v in u])
    print(f"\nheld-out {H}: n={len(u)} (real {int((clab == 0).sum())}, fake {int((clab == 1).sum())}); CLIP {name} C={C}")
    print(line("CNN", clab, nn)); print(line("CLIP-ML", clab, csc)); print(line("ensemble", clab, (nn + csc) / 2))
