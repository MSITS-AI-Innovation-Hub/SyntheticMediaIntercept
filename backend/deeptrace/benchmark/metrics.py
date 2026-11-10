from __future__ import annotations

from dataclasses import asdict, dataclass
from statistics import NormalDist

import numpy as np


@dataclass(frozen=True)
class Interval:
    estimate: float
    lower: float
    upper: float
    confidence: float
    n: int


def _z(confidence: float) -> float:
    return NormalDist().inv_cdf(0.5 + confidence / 2)


def wilson_interval(successes: int, n: int, confidence: float = 0.95) -> Interval:
    # Wilson instead of the normal approximation, which breaks down for small
    # samples and for rates near 0 or 1.
    if n < 0 or successes < 0 or successes > n:
        raise ValueError("need 0 <= successes <= n")
    if n == 0:
        return Interval(float("nan"), 0.0, 1.0, confidence, 0)
    z = _z(confidence)
    p = successes / n
    denom = 1 + z**2 / n
    centre = (p + z**2 / (2 * n)) / denom
    half = z * np.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / denom
    # Rounding can leave these bounds slightly off 0 or 1.
    lower = 0.0 if successes == 0 else max(0.0, float(centre - half))
    upper = 1.0 if successes == n else min(1.0, float(centre + half))
    return Interval(p, lower, upper, confidence, n)


def _check(y_true, y_score) -> tuple[np.ndarray, np.ndarray]:
    y = np.asarray(y_true)
    s = np.asarray(y_score, dtype=float)
    if y.shape != s.shape or y.ndim != 1:
        raise ValueError("y_true and y_score must be 1-D and the same length")
    if not np.isin(y, (0, 1)).all():
        raise ValueError("y_true must contain only 0 (authentic) and 1 (synthetic)")
    if np.isnan(s).any():
        raise ValueError("y_score contains NaN")
    return y.astype(int), s


def confusion(y_true, y_score, threshold: float = 0.5) -> dict[str, int]:
    y, s = _check(y_true, y_score)
    pred = s >= threshold
    return {
        "tp": int(np.sum(pred & (y == 1))),
        "fp": int(np.sum(pred & (y == 0))),
        "tn": int(np.sum(~pred & (y == 0))),
        "fn": int(np.sum(~pred & (y == 1))),
    }


def roc_auc(y_true, y_score) -> float:
    y, s = _check(y_true, y_score)
    n_pos, n_neg = int(y.sum()), int((1 - y).sum())
    if n_pos == 0 or n_neg == 0:
        raise ValueError("AUC needs both classes present")
    order = np.argsort(s, kind="mergesort")
    ranks = np.empty(len(s), dtype=float)
    sorted_s = s[order]
    i = 0
    while i < len(s):
        j = i
        while j + 1 < len(s) and sorted_s[j + 1] == sorted_s[i]:
            j += 1
        ranks[order[i : j + 1]] = (i + j) / 2 + 1
        i = j + 1
    u = ranks[y == 1].sum() - n_pos * (n_pos + 1) / 2
    return float(u / (n_pos * n_neg))


def roc_auc_interval(
    y_true, y_score, confidence: float = 0.95, n_boot: int = 2000, seed: int = 0
) -> Interval:
    y, s = _check(y_true, y_score)
    point = roc_auc(y, s)
    # Fixed seed so the same data always gives the same interval.
    rng = np.random.default_rng(seed)
    pos, neg = s[y == 1], s[y == 0]
    labels = np.r_[np.ones(len(pos), int), np.zeros(len(neg), int)]
    boots = np.empty(n_boot)
    for b in range(n_boot):
        bs = np.r_[rng.choice(pos, len(pos)), rng.choice(neg, len(neg))]
        boots[b] = roc_auc(labels, bs)
    alpha = (1 - confidence) / 2
    lo, hi = np.quantile(boots, [alpha, 1 - alpha])
    return Interval(point, float(lo), float(hi), confidence, len(y))


def roc_curve(y_true, y_score) -> dict[str, list[float]]:
    y, s = _check(y_true, y_score)
    n_pos, n_neg = int(y.sum()), int((1 - y).sum())
    thresholds = np.r_[np.inf, np.unique(s)[::-1]]
    fpr, tpr = [], []
    for t in thresholds:
        pred = s >= t
        tpr.append(float(np.sum(pred & (y == 1)) / n_pos) if n_pos else float("nan"))
        fpr.append(float(np.sum(pred & (y == 0)) / n_neg) if n_neg else float("nan"))
    return {"threshold": [float(t) for t in thresholds], "fpr": fpr, "tpr": tpr}


def eer(y_true, y_score) -> float:
    """Equal error rate: the point where the miss rate on synthetic files
    equals the false-alarm rate on authentic ones. Same method as the
    ASVspoof organisers' compute_eer, with synthetic as the target class.
    """
    y, s = _check(y_true, y_score)
    n_pos, n_neg = int(y.sum()), int((1 - y).sum())
    if n_pos == 0 or n_neg == 0:
        raise ValueError("EER needs both classes present")
    # Ties put synthetic first, as the reference does.
    order = np.lexsort((1 - y, s))
    pos_below = np.cumsum(y[order])
    neg_above = n_neg - (np.arange(1, len(s) + 1) - pos_below)
    fnr = np.r_[0.0, pos_below / n_pos]
    fpr = np.r_[1.0, neg_above / n_neg]
    i = int(np.argmin(np.abs(fnr - fpr)))
    return float((fnr[i] + fpr[i]) / 2)


def threshold_for_fpr(y_true, y_score, max_fpr: float) -> float:
    """Pass calibration data, not test data. A threshold chosen on the test set
    makes the test FPR look better than it is.
    """
    curve = roc_curve(y_true, y_score)
    ok = [t for t, f in zip(curve["threshold"], curve["fpr"]) if f <= max_fpr]
    return float(min(ok))


def calibration_curve(y_true, y_prob, n_bins: int = 10) -> dict:
    # Empty bins are kept so every plot has the same x-axis.
    y, p = _check(y_true, y_prob)
    if ((p < 0) | (p > 1)).any():
        raise ValueError("probabilities must be in [0, 1]")
    edges = np.linspace(0, 1, n_bins + 1)
    idx = np.clip(np.digitize(p, edges[1:-1], right=False), 0, n_bins - 1)
    bins = []
    ece = 0.0
    for b in range(n_bins):
        m = idx == b
        count = int(m.sum())
        if count:
            mean_pred = float(p[m].mean())
            frac_pos = float(y[m].mean())
            ci = wilson_interval(int(y[m].sum()), count)
            ece += count / len(y) * abs(frac_pos - mean_pred)
        else:
            mean_pred = frac_pos = float("nan")
            ci = wilson_interval(0, 0)
        bins.append(
            {
                "lower": float(edges[b]),
                "upper": float(edges[b + 1]),
                "count": count,
                "mean_predicted": mean_pred,
                "fraction_synthetic": frac_pos,
                "fraction_ci": [ci.lower, ci.upper],
            }
        )
    return {
        "bins": bins,
        "ece": float(ece),
        "brier": float(np.mean((p - y) ** 2)),
    }


def evaluate(
    y_true,
    y_score,
    threshold: float = 0.5,
    confidence: float = 0.95,
    n_bins: int = 10,
    n_boot: int = 2000,
    seed: int = 0,
) -> dict:
    y, s = _check(y_true, y_score)
    c = confusion(y, s, threshold)
    n_pos, n_neg = c["tp"] + c["fn"], c["fp"] + c["tn"]
    out = {
        "n": len(y),
        "n_synthetic": n_pos,
        "n_authentic": n_neg,
        "threshold": threshold,
        "confusion": c,
        "accuracy": asdict(wilson_interval(c["tp"] + c["tn"], len(y), confidence)),
        "tpr": asdict(wilson_interval(c["tp"], n_pos, confidence)),
        "fpr": asdict(wilson_interval(c["fp"], n_neg, confidence)),
        "fnr": asdict(wilson_interval(c["fn"], n_pos, confidence)),
        "roc_auc": None,
        "eer": None,
        "calibration": None,
    }
    if n_pos and n_neg:
        out["roc_auc"] = asdict(roc_auc_interval(y, s, confidence, n_boot, seed))
        out["eer"] = eer(y, s)
    if ((s >= 0) & (s <= 1)).all():
        out["calibration"] = calibration_curve(y, s, n_bins)
    return out
