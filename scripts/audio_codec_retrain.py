"""MP3-augmented refit of the ASVspoof 2019 LA audio head.

Protocol (fixed before the run): docs/audio-codec-protocol.md. Same head as
audio_asvspoof.py (frozen wav2vec2 XLS-R 300M at the pinned revision, layer 6,
mean+std pooling over 4 s clips, logistic regression); every train and dev
utterance is added a second time as an MP3 copy.

  python scripts/audio_codec_retrain.py extract --la LA --out feats_codec.npz
  python scripts/audio_codec_retrain.py fit --feats feats_codec.npz --out audio_codec_model.json --head head.npz

Runs on a GPU instance (deploy/gpu_job.py). Clips are prepared and pooled by
audio_asvspoof.prep_clip / pool_layers, the code the pipeline calls.
"""
import argparse, hashlib, json, os, subprocess
import numpy as np

from audio_asvspoof import CROP, SR, eer, metrics, pool_layers, prep_clip, read_protocol, sigmoid, train_lr

LAYERS = (6,)
BACKBONE = "facebook/wav2vec2-xls-r-300m"
REVISION = "1a640f32ac3e39899438a2931f9924c02f080a54"
TRAIN_BITRATES = ("32k", "64k", "96k", "128k", "192k")
EVAL_BITRATES = ("64k", "128k")


def pick(utt, choices):
    """Deterministic per-utterance bitrate."""
    return choices[int(hashlib.sha1(utt.encode()).hexdigest(), 16) % len(choices)]


def decode(path, bitrate=None):
    """16 kHz mono float32 samples; with a bitrate, after an MP3 encode."""
    tail = ["-f", "f32le", "-ac", "1", "-ar", str(SR), "-"]
    if bitrate is None:
        return np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", path, *tail],
                                            capture_output=True, check=True).stdout, np.float32)
    enc = subprocess.Popen(["ffmpeg", "-v", "error", "-i", path, "-f", "mp3", "-c:a", "libmp3lame",
                            "-b:a", bitrate, "-"], stdout=subprocess.PIPE)
    out = subprocess.run(["ffmpeg", "-v", "error", "-f", "mp3", "-i", "-", *tail],
                         stdin=enc.stdout, capture_output=True, check=True).stdout
    enc.stdout.close()
    if enc.wait() != 0:
        raise RuntimeError(f"mp3 encode failed: {path}")
    return np.frombuffer(out, np.float32)


def extract(a):
    import torch
    from transformers import AutoModel
    dev = "cuda"
    model = AutoModel.from_pretrained(BACKBONE, revision=REVISION).to(dev).half().eval()

    class DS(torch.utils.data.Dataset):
        def __init__(self, items):
            self.items = items

        def __len__(self):
            return len(self.items)

        def __getitem__(self, i):
            r = self.items[i]
            path = os.path.join(a.la, f"ASVspoof2019_LA_{r['split']}", "flac", r["utt"] + ".flac")
            return torch.from_numpy(prep_clip(decode(path, r["bitrate"]))), i

    out = {}
    for split in ("train", "dev", "eval"):
        bitrates = EVAL_BITRATES if split == "eval" else TRAIN_BITRATES
        items = [dict(r, split=split, bitrate=b) for r in read_protocol(a.la, split)
                 for b in (None, pick(r["utt"], bitrates))]
        dl = torch.utils.data.DataLoader(DS(items), batch_size=32, num_workers=a.workers)
        feats = np.zeros((len(items), len(LAYERS) * 2 * 1024), np.float16)
        with torch.no_grad():
            for k, (x, idx) in enumerate(dl):
                hs = model(x.to(dev).half(), output_hidden_states=True).hidden_states
                feats[idx.numpy()] = pool_layers(hs, LAYERS).cpu().numpy().astype(np.float16)
                if k % 200 == 0:
                    print(split, k * 32, len(items), flush=True)
        out[f"{split}_x"] = feats
        out[f"{split}_y"] = np.array([r["label"] for r in items])
        out[f"{split}_attack"] = np.array([r["attack"] for r in items])
        out[f"{split}_codec"] = np.array([r["bitrate"] or "clean" for r in items])
    np.savez(a.out, **out)


def by_codec(y, p, codec):
    res = {}
    groups = {c: codec == c for c in sorted(set(codec))}
    groups["mp3_any"] = codec != "clean"
    for name, m in groups.items():
        res[name] = dict(metrics(y[m], p[m], 0.5), eer=eer(y[m], p[m]))
    return res


def fit(a):
    import torch
    d = np.load(a.feats)
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    xtr = d["train_x"].astype(np.float32)
    mu = xtr.mean(0); sd = xtr.std(0) + 1e-6
    xtr = (xtr - mu) / sd
    xdv = (d["dev_x"].astype(np.float32) - mu) / sd
    best = None
    for wd in (1e-2, 1e-3, 1e-4):
        w = train_lr(torch, dev, xtr, d["train_y"], wd)
        e = eer(d["dev_y"], sigmoid(xdv @ w[:-1] + w[-1]))
        print("wd", wd, "dev EER (clean + mp3)", round(e, 5), flush=True)
        if best is None or e < best[0]:
            best = (e, wd, w)
    e, wd, w = best
    pdv = sigmoid(xdv @ w[:-1] + w[-1])
    out = dict(model=f"{BACKBONE}@{REVISION} frozen, layer 6 mean+std pooled, logistic head, "
                     "trained on ASVspoof 2019 LA train + MP3 copies",
               layers="L6", weight_decay=wd, dev_eer_clean_plus_mp3=e,
               dev_fixed_0_5=by_codec(d["dev_y"], pdv, d["dev_codec"]))
    # eval is scored once, after every choice above is frozen
    pe = sigmoid(((d["eval_x"].astype(np.float32) - mu) / sd) @ w[:-1] + w[-1])
    out["eval_fixed_0_5"] = by_codec(d["eval_y"], pe, d["eval_codec"])
    json.dump(out, open(a.out, "w"), indent=1, default=float)
    np.savez(a.head, w=w.astype(np.float32), mu=mu.astype(np.float32), sd=sd.astype(np.float32))
    np.savez(a.out.replace(".json", "_scores.npz"), dev=pdv, eval=pe)
    print(json.dumps(out, indent=1, default=float))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["extract", "fit"])
    ap.add_argument("--la"); ap.add_argument("--out"); ap.add_argument("--feats"); ap.add_argument("--head")
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    extract(a) if a.cmd == "extract" else fit(a)
