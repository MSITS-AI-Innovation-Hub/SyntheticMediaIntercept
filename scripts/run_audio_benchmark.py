"""Benchmark the audio model once on a manifest, scoring each file through
backend/audio_trained.py exactly as a report would (4 s windows, mean logit).
Same harness and run record as the video benchmarks; --group-by adds metrics per
value of manifest columns (e.g. codec).

  python scripts/run_audio_benchmark.py --manifest M.csv --dataset-name NAME --out DIR [--group-by codec,source]
"""
import argparse, json, sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "backend"))
from deeptrace.benchmark.metrics import evaluate                          # noqa: E402
from deeptrace.benchmark.runner import _json_safe, run_benchmark           # noqa: E402
from deeptrace.detectors.base import DetectionResult, Detector, Modality, SegmentFinding  # noqa: E402
from backend import audio_trained as at                                   # noqa: E402


class _NoAudit:
    def record(self, *a, **k):
        return {}


class AudioDetector(Detector):
    modality = Modality.AUDIO
    name = "w2v2-asvspoof-head"

    def __init__(self):
        info = at.info()
        self.version = f"head-{info['head_sha256'][:12]}+{info['backbone_revision'][:8]}"

    def detect(self, media_path):
        r = at.analyze_audio_trained(Path(media_path), _NoAudit())
        if r.get("audio_score") is None:
            raise ValueError(r.get("note", "no audio score"))
        segs = [SegmentFinding(start_s=s["segment_seconds"][0], end_s=s["segment_seconds"][1],
                               score=s["anomaly_score"], modality=Modality.AUDIO, label="voice_window_score")
                for s in r["segments"]]
        return DetectionResult(score=min(1.0, max(0.0, r["audio_score"])), detector_name=self.name,
                               detector_version=self.version, modality=Modality.AUDIO, segments=segs)


def by_group(items, columns):
    out = {}
    for col in columns:
        out[col] = {}
        for value in sorted({str(it.get(col)) for it in items}):
            sel = [it for it in items if str(it.get(col)) == value]
            y = np.array([it["label"] for it in sel]); s = np.array([it["score"] for it in sel])
            out[col][value] = evaluate(y, s, threshold=0.5, n_boot=500, seed=0)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--manifest", type=Path, required=True); ap.add_argument("--dataset-name", required=True)
    ap.add_argument("--out", type=Path, required=True); ap.add_argument("--group-by", default="")
    a = ap.parse_args()
    rec = run_benchmark(AudioDetector(), a.manifest, threshold=0.5, dataset_name=a.dataset_name)
    cols = [c for c in a.group_by.split(",") if c]
    if cols:
        rec["metrics_by_group"] = by_group(rec["items"], cols)
    a.out.mkdir(parents=True, exist_ok=True)
    f = a.out / f"{a.dataset_name}.json"
    # metrics_by_group is added after run_benchmark, so it needs the same NaN-to-null pass.
    f.write_text(json.dumps(_json_safe(rec), indent=2, default=lambda o: None), encoding="utf-8")
    m = rec["metrics"]
    print("run", rec["run_id"], "|", a.dataset_name, "| scored", rec["dataset"]["n_scored"],
          "failed", rec["dataset"]["n_failed"], flush=True)
    for k in ("accuracy", "tpr", "fpr"):
        print(f"  {k}: {m[k]['estimate']:.4f} [{m[k]['lower']:.4f}, {m[k]['upper']:.4f}]", flush=True)


if __name__ == "__main__":
    main()
