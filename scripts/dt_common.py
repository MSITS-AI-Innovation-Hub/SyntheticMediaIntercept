"""Preprocessing shared by training and inference (single source of truth)."""
import random
import cv2
import numpy as np

MEAN = np.array([0.485, 0.456, 0.406], np.float32)
STD = np.array([0.229, 0.224, 0.225], np.float32)
OUT = 224            # network input side
STORE = 256          # stored crop side
EVAL_FRAC = 0.925    # centre fraction used at evaluation


def _norm(bgr):
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB).astype(np.float32) / 255.0
    return np.ascontiguousarray(((rgb - MEAN) / STD).transpose(2, 0, 1))


def eval_prep(bgr):
    h = bgr.shape[0]
    s = int(round(EVAL_FRAC * h)); y0 = (h - s) // 2
    c = bgr[y0:y0 + s, y0:y0 + s]
    return _norm(cv2.resize(c, (OUT, OUT), interpolation=cv2.INTER_AREA))


def train_prep(bgr):
    """Robustness augmentation, applied identically to real and fake crops."""
    img = bgr
    if random.random() < 0.5:
        img = cv2.imdecode(cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, random.randint(40, 95)])[1], 1)
    if random.random() < 0.3:
        f = random.uniform(0.5, 0.9); h = img.shape[0]
        small = cv2.resize(img, (int(h * f), int(h * f)), interpolation=cv2.INTER_AREA)
        img = cv2.resize(small, (h, h), interpolation=cv2.INTER_LINEAR)
    if random.random() < 0.2:
        img = cv2.GaussianBlur(img, (0, 0), random.uniform(0.3, 1.2))
    h = img.shape[0]; s = int(round(random.uniform(0.85, 1.0) * h))
    y0, x0 = random.randint(0, h - s), random.randint(0, h - s)
    img = cv2.resize(img[y0:y0 + s, x0:x0 + s], (OUT, OUT), interpolation=cv2.INTER_AREA)
    if random.random() < 0.5:
        img = img[:, ::-1]
    a, b = random.uniform(0.85, 1.15), random.uniform(-15, 15)
    img = np.clip(img.astype(np.float32) * a + b, 0, 255).astype(np.uint8)
    return _norm(np.ascontiguousarray(img))
