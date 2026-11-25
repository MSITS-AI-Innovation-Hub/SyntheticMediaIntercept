"""Benchmark the multi-layer CLIP head once on a manifest: metrics at fixed 0.5 and at the
val-chosen threshold stored in models/clip_ml_head.cfg.json. Same harness as the CNN."""
import argparse, json, sys
from pathlib import Path
import numpy as np
REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "backend")); sys.path.insert(0, str(REPO / "scripts"))
from deeptrace.benchmark.runner import run_benchmark                    # noqa: E402
from deeptrace.benchmark.metrics import evaluate                         # noqa: E402
from deeptrace.detectors.base import DetectionResult, Detector, Modality, SegmentFinding  # noqa: E402
from deeptrace_face import FaceCropper                                   # noqa: E402
from backend import video_clip as vc                                     # noqa: E402


class ClipDetector(Detector):
    modality = Modality.VIDEO
    name = "clip-vitl14-ml-head"

    def __init__(self):
        self.cfg = json.loads(vc.CFG.read_text())
        self.version = f"head-{vc._sha(vc.HEAD)[:12]}+platt-val+yunet-8f"
        self.fc = FaceCropper(size=256, margin=1.3)

    def detect(self, media_path):
        crops = self.fc.crops(media_path, 8)
        if not crops:
            raise ValueError(f"no usable face found in {Path(media_path).name}")
        dec, score = vc.score_crops(crops)
        sig = lambda z: float(1 / (1 + np.exp(-(self.cfg["platt_coef"] * z + self.cfg["platt_intercept"]))))
        segs = [SegmentFinding(start_s=float(i), end_s=float(i + 1), score=sig(l), modality=Modality.VIDEO,
                label="face_crop_score", explanation="Per-frame CLIP-head score (Platt-mapped)") for i, l in enumerate(dec)]
        return DetectionResult(score=min(1.0, max(0.0, score)), detector_name=self.name, detector_version=self.version,
                               modality=Modality.VIDEO, segments=segs, calibrated=True)


def show(tag, m):
    print(f"  [{tag}] confusion {m['confusion']}")
    for k in ("accuracy", "tpr", "fpr"):
        print(f"    {k}: {m[k]['estimate']:.3f} [{m[k]['lower']:.3f}, {m[k]['upper']:.3f}]")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", type=Path, required=True); ap.add_argument("--dataset-name", required=True)
    ap.add_argument("--out", type=Path, default=REPO / "runs")
    a = ap.parse_args()
    det = ClipDetector()
    rec = run_benchmark(det, a.manifest, threshold=0.5, dataset_name=a.dataset_name)
    thr = det.cfg["threshold_val_fpr10"]
    y = np.array([i["label"] for i in rec["items"]]); s = np.array([i["score"] for i in rec["items"]])
    rec["metrics_at_val_threshold"] = {"threshold": thr, "chosen_on": "pooled validation videos (FPR <= 10%)",
                                       **evaluate(y, s, threshold=thr, n_boot=2000, seed=0)}
    a.out.mkdir(parents=True, exist_ok=True)
    f = a.out / f"{rec['run_id']}.json"; f.write_text(json.dumps(rec, indent=2, default=lambda o: None), encoding="utf-8")
    print("run", rec["run_id"], "|", a.dataset_name, "| scored", rec["dataset"]["n_scored"], "failed", rec["dataset"]["n_failed"])
    show("threshold 0.5", rec["metrics"]); show(f"val threshold {thr:.3f}", rec["metrics_at_val_threshold"])
    m = rec["metrics"]
    if m["roc_auc"]:
        print(f"    AUC {m['roc_auc']['estimate']:.3f} [{m['roc_auc']['lower']:.3f}, {m['roc_auc']['upper']:.3f}] EER {m['eer']:.3f}")


if __name__ == "__main__":
    main()
