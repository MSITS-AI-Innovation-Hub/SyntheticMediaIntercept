"""Summarise CNN leave-one-source-out runs (runs/loso_cnn/*.heldout.json).

Held-out source never used for training, selection or calibration.
Reports AUC, accuracy and FPR (with Wilson 95% CI) at the fixed 0.5
and at the val-chosen threshold stored in the run.
"""
import json, sys, glob, math
import numpy as np


def roc_auc_score(y, s):
    o = np.argsort(s, kind='mergesort'); r = np.empty(len(s)); r[o] = np.arange(1, len(s) + 1)
    n1 = int(np.sum(y)); n0 = len(y) - n1
    return float((r[np.asarray(y) == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


def wilson(k, n, z=1.96):
    if n == 0:
        return (float("nan"), float("nan"))
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (c - h, c + h)


def main(pattern="runs/loso_cnn/*.heldout.json"):
    for f in sorted(glob.glob(pattern)):
        d = json.load(open(f))
        y = np.array(d["label"]); s = np.array(d["logit"], float)
        p = 1 / (1 + np.exp(-(d["coef"] * s + d["intercept"])))
        print(f"\n{f}: held-out={d['excluded']} n={len(y)} (fake={int(y.sum())}, real={int((1-y).sum())})")
        print(f"  AUC {roc_auc_score(y, p):.3f}")
        for name, t in (("fixed 0.5", 0.5), (f"val thr {d['thr']:.4f}", d["thr"])):
            pred = p >= t
            acc = (pred == y).mean()
            fp = int(((pred == 1) & (y == 0)).sum()); nr = int((y == 0).sum())
            tp = int(((pred == 1) & (y == 1)).sum()); nf = int((y == 1).sum())
            lo, hi = wilson(fp, nr)
            print(f"  {name}: acc {acc:.3f}  FPR {fp/nr:.3f} [{lo:.3f},{hi:.3f}]  TPR {tp/nf:.3f}")


if __name__ == "__main__":
    main(*sys.argv[1:])
