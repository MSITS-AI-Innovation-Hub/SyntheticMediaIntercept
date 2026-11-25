"""Fit the final multi-layer CLIP head on FF++ + DFD + RTFS-10k train crops.

Selection (layer subset, C), Platt scaling and the operating threshold use the
pooled VAL videos of those three sources only. SDFVD and every test set are not
read. Writes models/clip_ml_head.npz and models/clip_ml_head.cfg.json.
"""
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
TRAIN_SRC = ["FF++", "DFD", "RTFS-10k"]
SUBSETS = {"L8": [0], "L12": [1], "L16": [2], "L20": [3], "L24": [4], "L12+16+20": [1, 2, 3], "all5": [0, 1, 2, 3, 4]}
LAYER_IDS = (8, 12, 16, 20, 24)


def feats(ls):
    return np.concatenate([blocks[i] for i in ls], 1) / math.sqrt(len(ls))


def video_scores(X, mask, w, b):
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


tm = np.isin(ds, TRAIN_SRC) & (sp == "train"); vm = np.isin(ds, TRAIN_SRC) & (sp == "val")
best = None
for name, ls in SUBSETS.items():
    X = feats(ls)
    for C in (0.3, 1, 10, 100, 1000):
        w, b = fit(X, tm, C); _, sc, lab = video_scores(X, vm, w, b); a = roc_auc_score(lab, sc)
        print(f"{name:10s} C={C:<6} val AUC {a:.4f}")
        if best is None or a > best[0]: best = (a, name, ls, C, w, b)
a, name, ls, C, w, b = best
X = feats(ls)
u, sc, lab = video_scores(X, vm, w, b)
# Platt scaling on pooled val videos (1-D logistic regression on the mean decision value)
pl = LogisticRegression(C=1e6, max_iter=1000).fit(sc.reshape(-1, 1), lab)
coef, icp = float(pl.coef_[0, 0]), float(pl.intercept_[0])
p = 1 / (1 + np.exp(-(coef * sc + icp)))
real = np.sort(p[lab == 0])[::-1]; k = int(math.floor(0.10 * len(real)))
thr = float(np.nextafter(real[k], 1.0))
pred = p >= thr
per = {}
vds = np.array([ds[vid == v][0] for v in u])
for s in TRAIN_SRC + ["pooled"]:
    m = np.ones(len(u), bool) if s == "pooled" else vds == s
    per[s] = dict(n=int(m.sum()), fpr=float((pred & (lab == 0) & m).sum() / max(1, ((lab == 0) & m).sum())),
                  tpr=float((pred & (lab == 1) & m).sum() / max(1, ((lab == 1) & m).sum())),
                  accuracy=float((pred == lab)[m].mean()))
cfg = dict(model="openai/clip-vit-large-patch14 frozen, CLS tokens (layer_norm) + logistic head",
           layer_ids=[LAYER_IDS[i] for i in ls], subset=name, C=C, platt_coef=coef, platt_intercept=icp,
           threshold_val_fpr10=thr, fitted_on="pooled val videos of FF++, DFD, RTFS-10k only",
           best_val_video_auc=float(a), n_val_videos=int(len(u)), val_at_threshold=per,
           feature_scaling="each layer block L2-normalised, concatenated, divided by sqrt(n_layers)")
np.savez(ROOT / "models/clip_ml_head.npz", w=w.astype(np.float32), b=np.float32(b))
json.dump(cfg, open(ROOT / "models/clip_ml_head.cfg.json", "w"), indent=1)
print(json.dumps({k: v for k, v in cfg.items() if k != "val_at_threshold"}, indent=1))
print(json.dumps(per, indent=1))
