"""Leave-one-source-out: CNN vs frozen-CLIP vs equal-weight ensemble.

No weights are tuned. Ensemble score = mean of the two log-odds (CNN Platt
log-odds from its own validation fit, CLIP logistic decision function), and
the decision rule is the fixed 0.5 (log-odds 0). The held-out source is never
used to train, select C, or set anything. SDFVD is excluded from training.

Usage: python scripts/ensemble_loso.py   (reads runs/loso_cnn/*.heldout.json)
"""
import json, math, sys
from pathlib import Path
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

ROOT = Path(__file__).resolve().parents[1]
d = np.load(ROOT / "data/processed/clip_feats.npz", allow_pickle=True)
X = d["feats"].astype(np.float32); X /= np.linalg.norm(X, axis=1, keepdims=True)
y, ds, sp, vid = d["label"], d["dataset"], d["split"], d["video"]
SRC = ["FF++", "DFD", "RTFS-10k"]
NAME = {"FF++": "ffpp", "DFD": "dfd", "RTFS-10k": "rtfs"}


def wilson(k, n, z=1.96):
    p = k / n; dn = 1 + z * z / n; c = (p + z * z / (2 * n)) / dn
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / dn
    return c - h, c + h


def video_scores(mask, w, b):
    s = X[mask] @ w + b; v = vid[mask]; yy = y[mask]
    u, inv = np.unique(v, return_inverse=True)
    sc = np.bincount(inv, s) / np.bincount(inv); lab = np.zeros(len(u), int); lab[inv] = yy
    return u, sc, lab


def fit(mask, C):
    w = np.zeros(mask.sum()); dd, yy = ds[mask], y[mask]
    for s in np.unique(dd):
        for l in (0, 1):
            m = (dd == s) & (yy == l)
            if m.any(): w[m] = 1.0 / m.sum()
    w *= len(w) / w.sum()
    lr = LogisticRegression(C=C, max_iter=2000); lr.fit(X[mask], yy, sample_weight=w)
    return lr.coef_[0], float(lr.intercept_[0])


def summarise(name, lab, logodds):
    pred = logodds >= 0
    nr, nf = int((lab == 0).sum()), int((lab == 1).sum())
    fp = int((pred & (lab == 0)).sum())
    lo, hi = wilson(fp, nr)
    return (f"  {name:9s} AUC {roc_auc_score(lab, logodds):.3f}  acc {(pred == lab).mean():.3f}  "
            f"FPR {fp / nr:.3f} [{lo:.3f},{hi:.3f}]  TPR {(pred & (lab == 1)).sum() / nf:.3f}")


for H in SRC:
    f = ROOT / "runs/loso_cnn" / f"loso_{NAME[H]}.heldout.json"
    if not f.exists():
        print(f"\n{H}: CNN fold not finished yet"); continue
    tr = [s for s in SRC if s != H]
    tm = np.isin(ds, tr) & (sp == "train"); vm = np.isin(ds, tr) & (sp == "val")
    best = None
    for C in (1, 10, 100, 1000, 10000):
        w, b = fit(tm, C); _, sc, lab = video_scores(vm, w, b); a = roc_auc_score(lab, sc)
        if best is None or a > best[0]: best = (a, C, w, b)
    _, C, w, b = best
    u, csc, clab = video_scores(ds == H, w, b)
    cnn = json.load(open(f))
    cmap = dict(zip(cnn["videos"], np.array(cnn["logit"], float) * cnn["coef"] + cnn["intercept"]))
    keep = [i for i, v in enumerate(u) if v in cmap]
    u, csc, clab = u[keep], csc[keep], clab[keep]
    nn = np.array([cmap[v] for v in u])
    print(f"\nheld-out {H}: n={len(u)} (real {int((clab == 0).sum())}, fake {int((clab == 1).sum())}), CLIP C={C}")
    print(summarise("CNN", clab, nn)); print(summarise("CLIP", clab, csc))
    print(summarise("ensemble", clab, (nn + csc) / 2))
