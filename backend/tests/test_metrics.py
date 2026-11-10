import numpy as np
import pytest
from sklearn.metrics import roc_auc_score
from sklearn.metrics import roc_curve as sk_roc_curve

from deeptrace.benchmark.metrics import (
    calibration_curve,
    confusion,
    eer,
    evaluate,
    roc_auc,
    roc_auc_interval,
    roc_curve,
    threshold_for_fpr,
    wilson_interval,
)


def synthetic_scores(n=500, seed=1, sep=1.5):
    rng = np.random.default_rng(seed)
    y = rng.integers(0, 2, n)
    s = 1 / (1 + np.exp(-(rng.normal(0, 1, n) + sep * (2 * y - 1))))
    return y, s


def test_wilson_known_value():
    # Matches statsmodels proportion_confint(10, 100, method="wilson").
    ci = wilson_interval(10, 100)
    assert ci.estimate == pytest.approx(0.10)
    assert ci.lower == pytest.approx(0.0552, abs=1e-4)
    assert ci.upper == pytest.approx(0.1744, abs=1e-4)


def test_wilson_edges_stay_in_unit_interval():
    zero = wilson_interval(0, 20)
    full = wilson_interval(20, 20)
    assert zero.lower == 0.0 and 0 < zero.upper < 0.2
    assert full.upper == 1.0 and 0.8 < full.lower < 1
    assert np.isnan(wilson_interval(0, 0).estimate)


def test_wilson_rejects_bad_counts():
    with pytest.raises(ValueError):
        wilson_interval(5, 3)


def test_confusion_threshold_inclusive():
    c = confusion([0, 0, 1, 1], [0.2, 0.5, 0.5, 0.9], threshold=0.5)
    assert c == {"tp": 2, "fp": 1, "tn": 1, "fn": 0}


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_auc_matches_sklearn(seed):
    y, s = synthetic_scores(seed=seed)
    assert roc_auc(y, s) == pytest.approx(roc_auc_score(y, s))


def test_auc_with_ties_matches_sklearn():
    y = np.array([0, 0, 1, 1, 0, 1, 1, 0])
    s = np.array([0.1, 0.5, 0.5, 0.9, 0.5, 0.1, 0.7, 0.3])
    assert roc_auc(y, s) == pytest.approx(roc_auc_score(y, s))


def test_auc_perfect_and_inverted():
    assert roc_auc([0, 0, 1, 1], [0.1, 0.2, 0.8, 0.9]) == 1.0
    assert roc_auc([0, 0, 1, 1], [0.9, 0.8, 0.2, 0.1]) == 0.0


def test_auc_needs_both_classes():
    with pytest.raises(ValueError):
        roc_auc([1, 1], [0.2, 0.3])


def test_auc_interval_contains_point_and_is_reproducible():
    y, s = synthetic_scores()
    a = roc_auc_interval(y, s, n_boot=300, seed=7)
    b = roc_auc_interval(y, s, n_boot=300, seed=7)
    assert a == b
    assert a.lower <= a.estimate <= a.upper


def test_roc_curve_matches_sklearn_points():
    y, s = synthetic_scores(n=60)
    ours = roc_curve(y, s)
    fpr, tpr, _ = sk_roc_curve(y, s, drop_intermediate=False)
    assert ours["fpr"] == pytest.approx(list(fpr))
    assert ours["tpr"] == pytest.approx(list(tpr))


def test_threshold_for_fpr_respects_bound():
    y, s = synthetic_scores()
    t = threshold_for_fpr(y, s, max_fpr=0.05)
    c = confusion(y, s, t)
    assert c["fp"] / (c["fp"] + c["tn"]) <= 0.05


def test_eer_hand_example():
    # Threshold between 0.4 and 0.6: one synthetic missed, one authentic flagged.
    assert eer([0, 0, 1, 1], [0.1, 0.6, 0.4, 0.9]) == 0.5


def test_eer_perfect_and_inverted():
    assert eer([0, 0, 1, 1], [0.1, 0.2, 0.8, 0.9]) == 0.0
    assert eer([0, 0, 1, 1], [0.9, 0.8, 0.2, 0.1]) == 1.0


def test_eer_is_where_fpr_meets_fnr():
    y, s = synthetic_scores(n=2000)
    fpr, tpr, _ = sk_roc_curve(y, s)
    crossing = np.argmin(np.abs(fpr - (1 - tpr)))
    assert eer(y, s) == pytest.approx(fpr[crossing], abs=0.01)


def test_eer_needs_both_classes():
    with pytest.raises(ValueError):
        eer([1, 1], [0.2, 0.3])


def test_calibration_perfectly_calibrated_has_low_ece():
    rng = np.random.default_rng(0)
    p = rng.uniform(0, 1, 50_000)
    y = (rng.uniform(0, 1, p.size) < p).astype(int)
    cal = calibration_curve(y, p, n_bins=10)
    assert cal["ece"] < 0.01
    assert sum(b["count"] for b in cal["bins"]) == p.size


def test_calibration_overconfident_has_high_ece():
    rng = np.random.default_rng(0)
    y = rng.integers(0, 2, 5000)
    p = np.where(y == 1, 0.99, 0.01)
    flip = rng.uniform(0, 1, y.size) < 0.3
    y = np.where(flip, 1 - y, y)
    assert calibration_curve(y, p)["ece"] > 0.25


def test_calibration_keeps_empty_bins_and_edge_values():
    cal = calibration_curve([0, 1, 1], [0.0, 1.0, 1.0], n_bins=5)
    assert len(cal["bins"]) == 5
    assert cal["bins"][0]["count"] == 1
    assert cal["bins"][-1]["count"] == 2
    assert cal["bins"][2]["count"] == 0


def test_evaluate_shape_and_consistency():
    y, s = synthetic_scores()
    r = evaluate(y, s, n_boot=200)
    c = r["confusion"]
    assert sum(c.values()) == r["n"] == len(y)
    assert r["fpr"]["estimate"] == pytest.approx(c["fp"] / (c["fp"] + c["tn"]))
    assert r["roc_auc"]["estimate"] == pytest.approx(roc_auc_score(y, s))
    for key in ("accuracy", "tpr", "fpr", "fnr"):
        assert r[key]["lower"] <= r[key]["estimate"] <= r[key]["upper"]
    assert r["eer"] is not None


def test_evaluate_single_class_skips_auc():
    r = evaluate([0, 0, 0], [0.1, 0.2, 0.9])
    assert r["roc_auc"] is None
    assert r["eer"] is None
    assert r["fpr"]["estimate"] == pytest.approx(1 / 3)


def test_input_validation():
    with pytest.raises(ValueError):
        evaluate([0, 2], [0.1, 0.2])
    with pytest.raises(ValueError):
        evaluate([0, 1], [0.1])
    with pytest.raises(ValueError):
        evaluate([0, 1], [0.1, float("nan")])
