"""Blink and facial-region consistency signals (proposal commitment 2).

Per video (up to 20 s, ~12 fps): MediaPipe FaceLandmarker blendshapes give eye-blink
scores; the 468-point face oval gives a mask used to compare an inner ring (just inside
the face boundary) with an outer ring (just outside).

Signals (all hand-crafted, reported as information, evaluated on VALIDATION videos only):
  blink_rate_per_min, blink_count, eye_open_frac, blink_duration_ms
  ring_dE_mean, ring_dE_std       Lab colour step across the face boundary
  sharp_ratio_mean                Laplacian variance inside / outside the boundary
  lr_dE_mean                      Lab difference between left and right face halves
Usage (separate venv with mediapipe):
  python scripts/face_signals.py eval --out runs/face_signals_val.csv
  python scripts/face_signals.py one <video>
"""
import csv, json, math, os, sys
from multiprocessing import Pool
from pathlib import Path
import cv2, numpy as np

ROOT = Path(__file__).resolve().parents[1]
MODEL = Path(os.environ.get("FACE_LANDMARKER_MODEL", ROOT / "models" / "face_landmarker.task"))  # MediaPipe face landmarker; download separately
OVAL = [10, 338, 297, 332, 284, 251, 389, 356, 454, 323, 361, 288, 397, 365, 379, 378, 400, 377, 152, 148, 176,
        149, 150, 136, 172, 58, 132, 93, 234, 127, 162, 21, 54, 103, 67, 109]
ROOTS = {"FF++": ROOT / "data/raw/ffpp_train", "DFD": ROOT / "data/raw/dfd_split", "RTFS-10k": ROOT / "data/raw/rtfs"}
_lm = None


def landmarker():
    global _lm
    if _lm is None:
        import mediapipe as mp
        from mediapipe.tasks import python as mpp
        from mediapipe.tasks.python import vision
        opts = vision.FaceLandmarkerOptions(base_options=mpp.BaseOptions(model_asset_path=str(MODEL)),
                                            running_mode=vision.RunningMode.IMAGE, num_faces=1,
                                            output_face_blendshapes=True)
        _lm = (vision.FaceLandmarker.create_from_options(opts), mp)
    return _lm


def signals(path, max_s=20, target_fps=12):
    import mediapipe as mp
    det, _ = landmarker()
    cap = cv2.VideoCapture(str(path)); fps = cap.get(cv2.CAP_PROP_FPS) or 25
    stride = max(1, int(round(fps / target_fps))); n_max = int(max_s * fps)
    blink, ring, sharp, lr = [], [], [], []
    i = 0; used = 0
    while i < n_max:
        ok, f = cap.read()
        if not ok:
            break
        if i % stride == 0:
            h, w = f.shape[:2]
            r = det.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(f, cv2.COLOR_BGR2RGB)))
            if r.face_landmarks:
                used += 1
                bs = {b.category_name: b.score for b in r.face_blendshapes[0]}
                blink.append(min(bs.get("eyeBlinkLeft", 0), bs.get("eyeBlinkRight", 0)))
                pts = np.array([[l.x * w, l.y * h] for l in r.face_landmarks[0]], np.float32)
                poly = pts[OVAL].astype(np.int32)
                m = np.zeros((h, w), np.uint8); cv2.fillPoly(m, [poly], 255)
                k = max(3, int(0.06 * math.sqrt(cv2.countNonZero(m))))
                ker = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * k + 1, 2 * k + 1))
                inner = cv2.subtract(m, cv2.erode(m, ker)); outer = cv2.subtract(cv2.dilate(m, ker), m)
                lab = cv2.cvtColor(f, cv2.COLOR_BGR2LAB).astype(np.float32)
                if inner.sum() and outer.sum():
                    mi, mo = lab[inner > 0].mean(0), lab[outer > 0].mean(0)
                    ring.append(float(np.linalg.norm(mi - mo)))
                    g = cv2.Laplacian(cv2.cvtColor(f, cv2.COLOR_BGR2GRAY), cv2.CV_32F)
                    sharp.append(float(g[inner > 0].var() / (g[outer > 0].var() + 1e-6)))
                cx = int(pts[OVAL][:, 0].mean()); left = m.copy(); left[:, cx:] = 0; right = m.copy(); right[:, :cx] = 0
                if left.sum() and right.sum():
                    lr.append(float(np.linalg.norm(lab[left > 0].mean(0) - lab[right > 0].mean(0))))
        i += 1
    cap.release()
    if used < 15:
        return None
    b = np.array(blink); closed = b > 0.5
    ev = [(j, j + 1) for j in range(len(closed)) if closed[j] and (j == 0 or not closed[j - 1])]
    n_ev = len(ev); dur_s = used * stride / fps
    runs, c = [], 0
    for v in closed:
        c = c + 1 if v else (runs.append(c) or 0) if c else 0
    return dict(frames_used=used, blink_count=n_ev, blink_rate_per_min=n_ev / max(dur_s, 1e-6) * 60,
                eye_open_frac=float(1 - closed.mean()), blink_duration_ms=float(np.mean(runs) * stride / fps * 1000) if runs else 0.0,
                ring_dE_mean=float(np.mean(ring)) if ring else float("nan"), ring_dE_std=float(np.std(ring)) if ring else float("nan"),
                sharp_ratio_mean=float(np.mean(sharp)) if sharp else float("nan"), lr_dE_mean=float(np.mean(lr)) if lr else float("nan"))


def _work(a):
    vid, label, ds = a
    p = ROOTS[ds] / vid.split(":", 1)[1]
    try:
        s = signals(p)
    except Exception as e:
        s = None
    return vid, label, ds, s


def auc(y, s):
    s = np.asarray(s, float); y = np.asarray(y); k = ~np.isnan(s); s, y = s[k], y[k]
    o = np.argsort(s, kind="mergesort"); r = np.empty(len(s)); r[o] = np.arange(1, len(s) + 1)
    n1 = y.sum(); n0 = len(y) - n1
    return float((r[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0))


if __name__ == "__main__":
    if sys.argv[1] == "one":
        print(json.dumps(signals(sys.argv[2]), indent=1)); raise SystemExit
    out = Path(sys.argv[sys.argv.index("--out") + 1])
    vids = {}
    for r in csv.DictReader(open(ROOT / "data/processed/mixed_faces/crops.csv", encoding="utf-8-sig")):
        if r["split"] == "val":
            vids[r["video"]] = (r["video"], int(r["label"]), r["dataset"])
    items = list(vids.values())
    with Pool(4) as pool:
        rows = pool.map(_work, items, chunksize=4)
    ok = [(v, l, d, s) for v, l, d, s in rows if s]
    cols = list(ok[0][3].keys())
    with open(out, "w", newline="") as fh:
        w = csv.writer(fh); w.writerow(["video", "label", "dataset"] + cols)
        for v, l, d, s in ok:
            w.writerow([v, l, d] + [s[c] for c in cols])
    y = np.array([l for _, l, _, _ in ok])
    print(f"scored {len(ok)} of {len(items)} validation videos (fake={int(y.sum())}, real={int((1 - y).sum())})")
    for c in cols[1:]:
        a_all = auc(y, [s[c] for *_, s in ok])
        per = {ds: round(auc(np.array([l for _, l, d, _ in ok if d == ds]), [s[c] for _, _, d, s in ok if d == ds]), 3)
               for ds in ROOTS}
        print(f"{c:22s} AUC pooled {a_all:.3f}  per-source {per}")
