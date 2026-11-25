"""Extract face crops (8 evenly spaced frames/video) with OpenCV YuNet.
Crop = largest detected face box expanded by --margin to a square, resized to
--size, saved as PNG (no extra lossy compression). Writes <out>/crops.csv.
Shared with the detector via deeptrace_face.py in this folder."""
import argparse, csv, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import cv2
from deeptrace_face import FaceCropper

ap = argparse.ArgumentParser()
ap.add_argument("--root", type=Path, required=True)   # contains labels.csv
ap.add_argument("--out", type=Path, required=True)
ap.add_argument("--frames", type=int, default=8)
ap.add_argument("--size", type=int, default=224)
ap.add_argument("--margin", type=float, default=1.3)
a = ap.parse_args()

fc = FaceCropper(size=a.size, margin=a.margin)
rows = list(csv.DictReader(open(a.root / "labels.csv", newline="", encoding="utf-8")))
a.out.mkdir(parents=True, exist_ok=True)
out_rows, no_face = [], 0
for n, r in enumerate(rows, 1):
    crops = fc.crops(a.root / r["path"], a.frames)
    if not crops:
        no_face += 1
    stem = Path(r["path"]).stem
    for k, img in enumerate(crops):
        rel = f"{r['split']}/{r['label']}/{stem}_f{k}.png"
        (a.out / rel).parent.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(a.out / rel), img)
        out_rows.append((rel, r["label"], r["method"], r["split"], r["path"]))
    if n % 50 == 0:
        print(f"  {n}/{len(rows)} videos, {len(out_rows)} crops, {no_face} videos with no face", flush=True)
with open(a.out / "crops.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f); w.writerow(["crop", "label", "method", "split", "video"]); w.writerows(out_rows)
print(f"done: {len(out_rows)} crops from {len(rows)} videos; {no_face} videos had no usable face")
