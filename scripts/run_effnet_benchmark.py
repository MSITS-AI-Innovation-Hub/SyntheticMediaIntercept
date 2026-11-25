"""Benchmark the fine-tuned EfficientNet-B0 face detector with the existing
deeptrace harness (run_benchmark), without modifying any tracked file.
Score = Platt(mean logit over up to 8 face crops). Files with no detectable
face raise and are recorded under 'failures' (excluded from metrics, counted)."""
import argparse, hashlib, json, sys
from pathlib import Path
import numpy as np
import torch, timm, cv2

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "backend"))
sys.path.insert(0, str(REPO / "scripts"))
from deeptrace.benchmark.runner import run_benchmark          # noqa: E402
from deeptrace.detectors.base import DetectionResult, Detector, Modality, SegmentFinding  # noqa: E402
from deeptrace_face import FaceCropper                         # noqa: E402

MEAN, STD = np.array([0.485, 0.456, 0.406], np.float32), np.array([0.229, 0.224, 0.225], np.float32)


class EffNetFFPPDetector(Detector):
    name = "effnet-b0-ffpp"
    modality = Modality.VIDEO

    def __init__(self, weights: Path, device="cuda"):
        self.dev = torch.device(device)
        cal = json.loads(weights.with_suffix(".platt.json").read_text())
        self.a, self.b = cal["coef"], cal["intercept"]
        self.model = timm.create_model("efficientnet_b0", pretrained=False, num_classes=1)
        self.model.load_state_dict(torch.load(weights, map_location="cpu"))
        self.model.to(self.dev).eval()
        h = hashlib.sha256(weights.read_bytes()).hexdigest()[:12]
        self.version = f"weights-{h}+platt-val+yunet-8f-224"
        self.fc = FaceCropper(size=224, margin=1.3)

    @torch.no_grad()
    def detect(self, media_path: Path) -> DetectionResult:
        crops = self.fc.crops(media_path, 8)
        if not crops:
            raise ValueError(f"no usable face found in {Path(media_path).name}")
        x = np.stack([((cv2.cvtColor(c, cv2.COLOR_BGR2RGB).astype(np.float32) / 255 - MEAN) / STD).transpose(2, 0, 1)
                      for c in crops])
        with torch.autocast("cuda", dtype=torch.float16):
            logits = self.model(torch.from_numpy(x).to(self.dev)).float().squeeze(1).cpu().numpy()
        score = float(1 / (1 + np.exp(-(self.a * logits.mean() + self.b))))
        segs = [SegmentFinding(start_s=float(i), end_s=float(i + 1), score=float(1 / (1 + np.exp(-(self.a * l + self.b)))),
                               modality=Modality.VIDEO, label="effnet_frame", explanation="Per-frame face-crop score (Platt-mapped)")
                for i, l in enumerate(logits)]
        return DetectionResult(score=min(1.0, max(0.0, score)), detector_name=self.name, detector_version=self.version,
                               modality=Modality.VIDEO, segments=segs, calibrated=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", type=Path, required=True)
    ap.add_argument("--weights", type=Path, required=True)
    ap.add_argument("--threshold", type=float, default=0.5)
    ap.add_argument("--dataset-name", default="ffpp_c23_subset")
    ap.add_argument("--out", type=Path, default=REPO / "runs")
    a = ap.parse_args()
    rec = run_benchmark(EffNetFFPPDetector(a.weights), a.manifest, threshold=a.threshold, dataset_name=a.dataset_name)
    a.out.mkdir(parents=True, exist_ok=True)
    f = a.out / f"{rec['run_id']}.json"
    f.write_text(json.dumps(rec, indent=2), encoding="utf-8")
    m = rec["metrics"]
    print("run", rec["run_id"], "->", f, "| scored", rec["dataset"]["n_scored"], "failed", rec["dataset"]["n_failed"])
    print("confusion", m["confusion"])
    for k in ("accuracy", "tpr", "fpr"):
        print(f"  {k}: {m[k]['estimate']:.3f} [{m[k]['lower']:.3f}, {m[k]['upper']:.3f}]")
    if m["roc_auc"]:
        print(f"  AUC: {m['roc_auc']['estimate']:.3f} [{m['roc_auc']['lower']:.3f}, {m['roc_auc']['upper']:.3f}]  EER {m['eer']:.3f}")
    if m["calibration"]:
        print("  ECE", round(m["calibration"]["ece"], 4))


if __name__ == "__main__":
    main()
