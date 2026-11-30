"""Voice model v2: training and selection (docs/v2-protocol.md, written before the run).

  split    --manifest ITW/manifest.csv --out DIR
           In-the-Wild by speaker: sha1(name) mod 10 >= 5 train, = 4 val, < 4 test, plus a
           2,000-clip sample of the test speakers (seed 1) for the field conditions
  extract  --la LA --itw ITW --split DIR --out DIR
           features of every training clip (clean and one degraded copy) and validation clip;
           test clips are never read here
  la-eval  --la LA
           LA/eval_manifest.csv for the test run (paths relative to LA, as the benchmark runner expects)
  fit      --feats DIR --out DIR
           12 candidates (4 layer sets x 3 weight decays), chosen on validation, bias set so 5% of
           In-the-Wild validation real clips score >= 0.5; writes the head and its config

Clips are prepared and pooled by audio_asvspoof.prep_clip and pool_layers, the code the pipeline
calls, so the pipeline scores test files exactly as the head was trained. Runs on a GPU instance.
"""
import argparse, csv, hashlib, json, os, random, subprocess
from pathlib import Path

import numpy as np

from audio_asvspoof import SR, eer, pool_layers, prep_clip, read_protocol, sigmoid, train_lr

BACKBONE = "facebook/wav2vec2-xls-r-300m"
REVISION = "1a640f32ac3e39899438a2931f9924c02f080a54"
STORED = (3, 6, 9, 12)  # layers whose mean+std are stored; candidates pick from these
CANDIDATE_LAYERS = ((6,), (3, 6, 9), (6, 9, 12), (3, 6, 9, 12))
WEIGHT_DECAYS = (1e-2, 1e-3, 1e-4)
AUGS = ("mp3", "opus", "aac", "telephone", "noise", "reverb")
VAL_FPR = 0.05


def bucket(name: str) -> int:
    return int(hashlib.sha1(name.encode()).hexdigest(), 16) % 10


def itw_part(speaker: str) -> str:
    b = bucket(speaker)
    return "test" if b < 4 else "val" if b == 4 else "train"


def split(a):
    rows = list(csv.DictReader(open(a.manifest, encoding="utf-8")))
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    parts = {p: [r for r in rows if itw_part(r["speaker"]) == p] for p in ("train", "val", "test")}
    for p, rs in parts.items():
        with open(out / f"itw_{p}.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=["path", "label", "speaker"]); w.writeheader(); w.writerows(rs)
        print(p, len(rs), "clips,", len({r["speaker"] for r in rs}), "speakers,", sum(int(r["label"]) for r in rs), "fake")
    sample = random.Random(1).sample(parts["test"], min(2000, len(parts["test"])))
    with open(out / "itw_test_sample2000.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["path", "label", "speaker"]); w.writeheader(); w.writerows(sample)


def la_eval(a):
    rows = [{"path": f"ASVspoof2019_LA_eval/flac/{r['utt']}.flac", "label": r["label"], "attack": r["attack"]}
            for r in read_protocol(a.la, "eval")]
    with open(Path(a.la) / "eval_manifest.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=["path", "label", "attack"]); w.writeheader(); w.writerows(rows)
    print("LA eval", len(rows), "trials")


def _ffmpeg(args, data=None):
    return subprocess.run(["ffmpeg", "-v", "error", *args], input=data, capture_output=True, check=True).stdout


def decode(path) -> np.ndarray:
    return np.frombuffer(_ffmpeg(["-i", str(path), "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"]), np.float32).copy()


def _codec(x, fmt, codec, bitrate, read_fmt=None):
    """Encode and decode again; read_fmt names the demuxer when it differs from the muxer (AAC: adts / aac)."""
    raw = x.astype(np.float32).tobytes()
    enc = _ffmpeg(["-f", "f32le", "-ar", str(SR), "-ac", "1", "-i", "-", "-c:a", codec, "-b:a", bitrate, "-f", fmt, "-"], raw)
    return np.frombuffer(_ffmpeg(["-f", read_fmt or fmt, "-i", "-", "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"], enc),
                         np.float32).copy()


def degrade(x: np.ndarray, name: str) -> tuple[np.ndarray, str]:
    """One degraded copy, the kind and its parameters fixed by a hash of the file name."""
    from scipy import signal
    rng = np.random.default_rng(int(hashlib.sha1(("aug:" + name).encode()).hexdigest(), 16) % (2 ** 32))
    kind = AUGS[rng.integers(len(AUGS))]
    if kind == "mp3":
        y = _codec(x, "mp3", "libmp3lame", f"{rng.choice([32, 64, 96, 128, 192])}k")
    elif kind == "opus":
        y = _codec(x, "ogg", "libopus", f"{rng.choice([16, 24, 32])}k")
    elif kind == "aac":
        y = _codec(x, "adts", "aac", f"{rng.choice([64, 96, 128])}k", read_fmt="aac")
    elif kind == "telephone":
        sos = signal.butter(6, [300, 3400], btype="bandpass", fs=SR, output="sos")
        y = signal.resample_poly(signal.resample_poly(signal.sosfilt(sos, x), 1, 2), 2, 1)
    elif kind == "noise":
        snr = rng.uniform(5, 20)
        p = float(np.mean(x ** 2)) or 1e-8
        y = x + rng.normal(0, np.sqrt(p / 10 ** (snr / 10)), len(x))
    else:  # reverb: a random synthetic room response, decay time 0.2-0.9 s
        rt60 = rng.uniform(0.2, 0.9)
        n = int(rt60 * SR)
        rir = rng.normal(0, 1, n) * np.exp(-6.9 * np.arange(n) / n)
        rir[0] = 1.0
        y = signal.fftconvolve(x, rir / np.abs(rir).sum() * 4)[:len(x)]
    y = np.asarray(y, np.float32)
    return y / max(1.0, float(np.abs(y).max())), kind


def items_for(a, part):
    """(path, label, domain, name, degrade?) for a training or validation part; test is never listed."""
    out = []
    la_split = {"train": "train", "val": "dev"}[part]
    for r in read_protocol(a.la, la_split):
        path = os.path.join(a.la, f"ASVspoof2019_LA_{la_split}", "flac", r["utt"] + ".flac")
        out.append((path, r["label"], "la", r["utt"], False))
    for r in csv.DictReader(open(Path(a.split) / f"itw_{part}.csv", encoding="utf-8")):
        out.append((os.path.join(a.itw, r["path"]), int(r["label"]), "itw", r["path"], False))
    if part == "train":
        out += [(p, y, d, n, True) for p, y, d, n, _ in out]
    return out


def extract(a):
    import torch
    from transformers import AutoModel
    model = AutoModel.from_pretrained(BACKBONE, revision=REVISION).to("cuda").half().eval()

    class DS(torch.utils.data.Dataset):
        def __init__(self, items):
            self.items = items

        def __len__(self):
            return len(self.items)

        def __getitem__(self, i):
            path, _, _, name, aug = self.items[i]
            x = decode(path)
            if aug:
                x, _ = degrade(x, name)
            return torch.from_numpy(prep_clip(x)), i

    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    for part in ("train", "val"):
        items = items_for(a, part)
        feats = np.zeros((len(items), len(STORED) * 2 * 1024), np.float16)
        dl = torch.utils.data.DataLoader(DS(items), batch_size=32, num_workers=a.workers)
        with torch.no_grad():
            for k, (x, idx) in enumerate(dl):
                hs = model(x.to("cuda").half(), output_hidden_states=True).hidden_states
                feats[idx.numpy()] = pool_layers(hs, STORED).cpu().numpy().astype(np.float16)
                if k % 200 == 0:
                    print(part, k * 32, "/", len(items), flush=True)
        np.savez(out / f"{part}.npz", x=feats, y=np.array([i[1] for i in items]),
                 domain=np.array([i[2] for i in items]), name=np.array([i[3] for i in items]),
                 augmented=np.array([i[4] for i in items]))
        print("wrote", out / f"{part}.npz", feats.shape, flush=True)


def columns(layers):
    idx = []
    for L in layers:
        k = STORED.index(L)
        idx += list(range(k * 2048, (k + 1) * 2048))
    return np.array(idx)


def rates(y, p):
    pred = p >= 0.5
    real, fake = y == 0, y == 1
    return {"n_real": int(real.sum()), "n_fake": int(fake.sum()), "fpr": float(pred[real].mean()),
            "tpr": float(pred[fake].mean()), "eer": eer(y, p)}


def fit(a):
    import torch
    d_tr, d_va = np.load(Path(a.feats) / "train.npz"), np.load(Path(a.feats) / "val.npz")
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    ytr, yva, dom = d_tr["y"], d_va["y"], d_va["domain"]
    la, itw = dom == "la", dom == "itw"
    table, best = [], None
    for layers in CANDIDATE_LAYERS:
        cols = columns(layers)
        xtr = d_tr["x"][:, cols].astype(np.float32)
        mu = xtr.mean(0); sd = xtr.std(0) + 1e-6
        xtr = (xtr - mu) / sd
        xva = (d_va["x"][:, cols].astype(np.float32) - mu) / sd
        for wd in WEIGHT_DECAYS:
            w = train_lr(torch, dev, xtr, ytr, wd)
            z = xva @ w[:-1] + w[-1]
            e_la, e_itw = eer(yva[la], z[la]), eer(yva[itw], z[itw])
            row = {"layers": list(layers), "weight_decay": wd, "val_eer_la_dev": e_la, "val_eer_itw": e_itw,
                   "val_eer_mean": (e_la + e_itw) / 2}
            table.append(row)
            print(json.dumps(row), flush=True)
            if best is None or row["val_eer_mean"] < best[0]["val_eer_mean"]:
                best = (row, w.copy(), mu, sd, z)
    row, w, mu, sd, z = best
    # Shift the bias so that 5% of In-the-Wild validation real clips score at or above 0.5.
    shift = float(np.quantile(z[itw & (yva == 0)], 1 - VAL_FPR))
    w[-1] -= shift
    p = sigmoid(z - shift)
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    np.savez(out / "audio_w2v2_head_v2.npz", w=w.astype(np.float32), mu=mu.astype(np.float32), sd=sd.astype(np.float32))
    cfg = {
        "model": f"{BACKBONE} frozen, layers {row['layers']} mean+std pooled, logistic head, trained on ASVspoof "
                 "2019 LA train and In-the-Wild training speakers, each clip also degraded once",
        "version": "w2v2-head-v2", "backbone": BACKBONE, "backbone_revision": REVISION,
        "layer_ids": row["layers"], "clip_seconds": 4, "sample_rate": SR, "weight_decay": row["weight_decay"],
        "bias_shift_for_val_fpr": {"target_fpr": VAL_FPR, "shift": shift},
        "fitted_on": "ASVspoof 2019 LA train and In-the-Wild speakers with sha1(name) mod 10 >= 5, each clip clean "
                     "and once degraded (MP3, Opus, AAC, telephone, noise or reverberation, by hash); chosen on LA dev "
                     "and In-the-Wild speakers mod 10 = 4",
        "protocol": "docs/v2-protocol.md (written before the run)",
        "selection": table,
        "validation_at_0_5": {"ASVspoof 2019 LA dev": rates(yva[la], p[la]),
                              "In-the-Wild validation speakers": rates(yva[itw], p[itw])},
        "n_train": int(len(ytr)), "n_val": int(len(yva)),
    }
    (out / "audio_w2v2_head_v2.cfg.json").write_text(json.dumps(cfg, indent=1, default=float) + "\n")
    print(json.dumps({k: cfg[k] for k in ("layer_ids", "weight_decay", "validation_at_0_5")}, indent=1, default=float))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("split"); s.add_argument("--manifest", required=True); s.add_argument("--out", required=True)
    e = sub.add_parser("extract")
    for k in ("--la", "--itw", "--split", "--out"):
        e.add_argument(k, required=True)
    e.add_argument("--workers", type=int, default=4)
    f = sub.add_parser("fit"); f.add_argument("--feats", required=True); f.add_argument("--out", required=True)
    le = sub.add_parser("la-eval"); le.add_argument("--la", required=True)
    a = ap.parse_args()
    {"split": split, "extract": extract, "fit": fit, "la-eval": la_eval}[a.cmd](a)
