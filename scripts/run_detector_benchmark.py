"""Benchmark a trained detector once on a test manifest; report metrics at the fixed
0.5 and at the operating threshold chosen on validation (stored in the .cfg.json)."""
import argparse, hashlib, json, sys
from pathlib import Path
import numpy as np, timm, torch
REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "backend")); sys.path.insert(0, str(REPO / "scripts"))
from deeptrace.benchmark.runner import run_benchmark                    # noqa: E402
from deeptrace.benchmark.metrics import evaluate                         # noqa: E402
from deeptrace.detectors.base import DetectionResult, Detector, Modality, SegmentFinding  # noqa: E402
from deeptrace_face import FaceCropper                                   # noqa: E402
import dt_common as C                                                    # noqa: E402


class FaceDetector(Detector):
    modality = Modality.VIDEO
    def __init__(self, weights: Path):
        cfg = json.loads(weights.with_suffix(".cfg.json").read_text()); self.cfg = cfg
        self.name = f"{cfg['arch']}-mixed"; self.dev = torch.device("cuda")
        self.model = timm.create_model(cfg["arch"], pretrained=False, num_classes=1)
        self.model.load_state_dict(torch.load(weights, map_location="cpu")); self.model.to(self.dev).eval()
        self.version = f"weights-{hashlib.sha256(weights.read_bytes()).hexdigest()[:12]}+platt-val+yunet-8f"
        self.fc = FaceCropper(size=C.STORE, margin=1.3)
    @torch.no_grad()
    def detect(self, media_path):
        crops = self.fc.crops(media_path, 8)
        if not crops: raise ValueError(f"no usable face found in {Path(media_path).name}")
        x = torch.from_numpy(np.stack([C.eval_prep(c) for c in crops])).to(self.dev)
        with torch.autocast("cuda", dtype=torch.float16):
            lg = self.model(x).float().squeeze(1).cpu().numpy()
        sig = lambda z: float(1 / (1 + np.exp(-(self.cfg["coef"] * z + self.cfg["intercept"]))))
        segs = [SegmentFinding(start_s=float(i), end_s=float(i + 1), score=sig(l), modality=Modality.VIDEO,
                label="face_crop_score", explanation="Per-frame face-crop score (Platt-mapped)") for i, l in enumerate(lg)]
        return DetectionResult(score=min(1.0, max(0.0, sig(lg.mean()))), detector_name=self.name, detector_version=self.version,
                               modality=Modality.VIDEO, segments=segs, calibrated=True)


def show(tag, m):
    c = m["confusion"]; print(f"  [{tag}] confusion {c}")
    for k in ("accuracy", "tpr", "fpr"): print(f"    {k}: {m[k]['estimate']:.3f} [{m[k]['lower']:.3f}, {m[k]['upper']:.3f}]")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", type=Path, required=True); ap.add_argument("--weights", type=Path, required=True)
    ap.add_argument("--dataset-name", required=True); ap.add_argument("--out", type=Path, default=REPO / "runs")
    a = ap.parse_args()
    det = FaceDetector(a.weights)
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
    if m["roc_auc"]: print(f"    AUC {m['roc_auc']['estimate']:.3f} [{m['roc_auc']['lower']:.3f}, {m['roc_auc']['upper']:.3f}] EER {m['eer']:.3f}")


if __name__ == "__main__":
    main()
