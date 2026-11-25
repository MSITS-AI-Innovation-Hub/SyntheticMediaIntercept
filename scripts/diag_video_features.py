"""Diagnostic only: per-file mean of each video-baseline feature for every
manifest row, so we can see which signals separate real from synthetic.
Calls backend.video.analyze_video unchanged. Does not change scoring."""
import argparse, csv, sys
from pathlib import Path
import numpy as np
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend import video  # noqa: E402

class NoAudit:
    def record(self, *a, **k): return {}

ap = argparse.ArgumentParser()
ap.add_argument("--manifest", type=Path, required=True)
ap.add_argument("--out", type=Path, required=True)
a = ap.parse_args()
FEATS = ["high_frequency", "blockiness", "blur", "temporal_inconsistency"]
rows = list(csv.DictReader(open(a.manifest, newline="", encoding="utf-8-sig")))
out = []
for r in rows:
    res = video.analyze_video(a.manifest.parent / r["path"], NoAudit())
    segs = res["segments"]
    rec = {"path": r["path"], "label": r["label"], "method": r["method"], "n_frames": len(segs)}
    for f in FEATS:
        rec[f] = float(np.mean([s["features"][f] for s in segs])) if segs else ""
    rec["file_score"] = float(np.mean([s["anomaly_score"] for s in segs])) if segs else ""
    flagged = sum(1 for s in segs if s["anomaly_types"])
    rec["frames_with_flags"] = flagged
    out.append(rec)
with open(a.out, "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
print("wrote", a.out, len(out), "rows")
