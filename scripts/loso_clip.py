"""Leave-one-source-out (LOSO) generalisation test on frozen CLIP features.
For each held-out source: fit on the other sources' train crops, choose C and the operating
threshold on the other sources' VAL videos only (val FPR <= 10%), then score the held-out source.
Held-out source labels are used only for the final metrics."""
import sys, numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
d = np.load(sys.argv[1] if len(sys.argv) > 1 else "data/processed/clip_feats.npz", allow_pickle=True)
X = d["feats"].astype(np.float32); X /= np.linalg.norm(X, axis=1, keepdims=True)
y, ds, sp, vid = d["label"], d["dataset"], d["split"], d["video"]
SRC = ["FF++", "DFD", "RTFS-10k", "SDFVD"]

def video_scores(mask, w, b):
    s = X[mask] @ w + b; v = vid[mask]; yy = y[mask]
    u, inv = np.unique(v, return_inverse=True)
    sc = np.bincount(inv, s) / np.bincount(inv); lab = np.zeros(len(u), int); lab[inv] = yy
    return sc, lab
def fit(mask, C):
    # balance every (source,label) cell equally
    w = np.zeros(mask.sum()); dd, yy = ds[mask], y[mask]
    for s in np.unique(dd):
        for l in (0, 1):
            m = (dd == s) & (yy == l)
            if m.any(): w[m] = 1.0 / m.sum()
    w *= len(w) / w.sum()
    lr = LogisticRegression(C=C, max_iter=2000); lr.fit(X[mask], yy, sample_weight=w)
    return lr.coef_[0], float(lr.intercept_[0])
def metrics(sc, lab, thr):
    p = sc > thr; neg, pos = lab == 0, lab == 1
    return dict(acc=float((p == lab).mean()), tpr=float(p[pos].mean()), fpr=float(p[neg].mean()))
def val_thr(sc, lab):
    r = np.sort(sc[lab == 0])[::-1]; k = int(0.10 * len(r)); return float(np.nextafter(r[k], np.inf))

print("held-out | train sources | C | val AUC (other srcs) | HELD-OUT: AUC  | @0.5 acc/tpr/fpr | @val-thr acc/tpr/fpr")
for H in SRC + ["(none: in-distribution val)"]:
    tr_src = [s for s in SRC if s != H and s != "SDFVD"] if H != "SDFVD" else ["FF++", "DFD", "RTFS-10k"]
    if H == "SDFVD": pass
    else: tr_src = [s for s in SRC if s != H and s != "SDFVD"]      # SDFVD is never used as training here
    tm = np.isin(ds, tr_src) & (sp == "train"); vm = np.isin(ds, tr_src) & (sp == "val")
    best = None
    for C in (1, 10, 100, 1000, 10000):
        w, b = fit(tm, C); sc, lab = video_scores(vm, w, b); a = roc_auc_score(lab, sc)
        if best is None or a > best[0]: best = (a, C, w, b)
    a, C, w, b = best
    sc, lab = video_scores(vm, w, b); thr = val_thr(sc, lab)
    if H in SRC:
        hm = ds == H; hs, hl = video_scores(hm, w, b)
        m5, mv = metrics(hs, hl, 0.0), metrics(hs, hl, thr)
        print(f"{H:9s}| {'+'.join(tr_src):22s}| {C:<5}| {a:.3f} | {roc_auc_score(hl, hs):.3f}  | {m5['acc']:.3f}/{m5['tpr']:.3f}/{m5['fpr']:.3f} | {mv['acc']:.3f}/{mv['tpr']:.3f}/{mv['fpr']:.3f}")
    else:
        mv = metrics(sc, lab, thr)
        print(f"{'in-dist':9s}| {'+'.join(tr_src):22s}| {C:<5}| {a:.3f} | (val videos) acc/tpr/fpr at val thr {mv['acc']:.3f}/{mv['tpr']:.3f}/{mv['fpr']:.3f}")

