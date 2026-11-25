"""Shared face cropping (YuNet) used by both extract_faces.py and the detector,
so training and inference preprocess identically."""
import urllib.request
from pathlib import Path
import cv2
import numpy as np

YUNET_URL = ("https://github.com/opencv/opencv_zoo/raw/main/models/"
             "face_detection_yunet/face_detection_yunet_2023mar.onnx")
YUNET_PATH = Path(__file__).resolve().parents[1] / "models" / "face_detection_yunet_2023mar.onnx"


class FaceCropper:
    def __init__(self, size=224, margin=1.3, score_thr=0.7):
        if not YUNET_PATH.exists():
            YUNET_PATH.parent.mkdir(parents=True, exist_ok=True)
            urllib.request.urlretrieve(YUNET_URL, YUNET_PATH)
        self.size, self.margin, self.score_thr = size, margin, score_thr
        self.det = cv2.FaceDetectorYN.create(str(YUNET_PATH), "", (320, 320), score_thr, 0.3, 5000)

    def _crop(self, frame):
        h, w = frame.shape[:2]
        self.det.setInputSize((w, h))
        _, faces = self.det.detect(frame)
        if faces is None or len(faces) == 0:
            return None
        x, y, bw, bh = faces[np.argmax(faces[:, 2] * faces[:, 3])][:4]
        cx, cy, side = x + bw / 2, y + bh / 2, max(bw, bh) * self.margin
        x0, y0 = int(round(cx - side / 2)), int(round(cy - side / 2))
        x1, y1 = int(round(cx + side / 2)), int(round(cy + side / 2))
        pad = max(0, -x0, -y0, x1 - w, y1 - h)
        if pad:
            frame = cv2.copyMakeBorder(frame, pad, pad, pad, pad, cv2.BORDER_REFLECT)
            x0, y0, x1, y1 = x0 + pad, y0 + pad, x1 + pad, y1 + pad
        crop = frame[y0:y1, x0:x1]
        if crop.size == 0:
            return None
        return cv2.resize(crop, (self.size, self.size), interpolation=cv2.INTER_AREA)

    def crops(self, video_path, n_frames=8):
        cap = cv2.VideoCapture(str(video_path))
        total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        if total <= 0:
            cap.release(); return []
        out = []
        for idx in np.linspace(0, total - 1, n_frames).astype(int):
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(idx))
            ok, frame = cap.read()
            if not ok:
                continue
            c = self._crop(frame)
            if c is not None:
                out.append(c)   # BGR uint8
        cap.release()
        return out
