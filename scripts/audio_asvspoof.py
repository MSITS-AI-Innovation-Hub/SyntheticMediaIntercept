"""ASVspoof 2019 LA audio spoof detector: frozen SSL embeddings + logistic head.

Protocol (documented for validation):
  * Train on LA train, choose layer set / regularisation / threshold on LA dev ONLY.
  * LA eval (unseen attacks A07-A19) is scored once with the frozen choice.
  * label: spoof = 1, bonafide = 0. False positive = bonafide called spoof.
  * Operating threshold = largest value keeping dev bonafide FPR <= 10%.
  * Fixed 0.5 is reported alongside.

Usage:
  python audio_asvspoof.py extract --la LA --out feats.npz
  python audio_asvspoof.py fit --feats feats.npz --out audio_model.json
"""
import argparse, json, math, os
import numpy as np

LAYERS = (6, 12, 18, 24)
SR = 16000
CROP = 4 * SR


def prep_clip(x):
    """One clip as the model saw it in training: mono, exactly CROP samples
    (short clips tiled, long ones cut), zero mean and unit variance.
    backend/audio_trained.py calls this too, so inference cannot drift."""
    x = np.asarray(x, dtype=np.float32)
    if x.ndim > 1:
        x = x.mean(1)
    if len(x) < CROP:
        x = np.tile(x, math.ceil(CROP / max(len(x), 1)))
    x = x[:CROP]
    return (x - x.mean()) / (x.std() + 1e-7)


def pool_layers(hidden_states, layers=LAYERS):
    """Mean and std over time of each chosen layer, concatenated."""
    import torch
    f = []
    for L in layers:
        h = hidden_states[L].float()
        f += [h.mean(1), h.std(1)]
    return torch.cat(f, 1)


def read_protocol(la, split):
    name = {"train": "train.trn", "dev": "dev.trl", "eval": "eval.trl"}[split]
    p = os.path.join(la, "ASVspoof2019_LA_cm_protocols", f"ASVspoof2019.LA.cm.{name}.txt")
    rows = []
    for line in open(p):
        s = line.split()
        if len(s) >= 5:
            rows.append(dict(utt=s[1], attack=s[3], label=int(s[4] == "spoof")))
    return rows


def extract(a):
    import torch, soundfile as sf
    from transformers import AutoModel
    dev = "cuda"
    model = AutoModel.from_pretrained("facebook/wav2vec2-xls-r-300m",
                                      revision="1a640f32ac3e39899438a2931f9924c02f080a54")  # pinned.to(dev).half().eval()

    class DS(torch.utils.data.Dataset):
        def __init__(self, items):
            self.items = items
        def __len__(self):
            return len(self.items)
        def __getitem__(self, i):
            r = self.items[i]
            x, sr = sf.read(os.path.join(a.la, f"ASVspoof2019_LA_{r['split']}", "flac", r["utt"] + ".flac"), dtype="float32")
            return torch.from_numpy(prep_clip(x)), i

    out = {}
    for split in ("train", "dev", "eval"):
        rows = read_protocol(a.la, split)
        for r in rows:
            r["split"] = split
        dl = torch.utils.data.DataLoader(DS(rows), batch_size=32, num_workers=3)
        feats = np.zeros((len(rows), len(LAYERS) * 2 * 1024), np.float16)
        with torch.no_grad():
            for k, (x, idx) in enumerate(dl):
                hs = model(x.to(dev).half(), output_hidden_states=True).hidden_states
                feats[idx.numpy()] = pool_layers(hs).cpu().numpy().astype(np.float16)
                if k % 100 == 0:
                    print(split, k * 32, len(rows), flush=True)
        out[f"{split}_x"] = feats
        out[f"{split}_y"] = np.array([r["label"] for r in rows])
        out[f"{split}_attack"] = np.array([r["attack"] for r in rows])
    np.savez(a.out, **out)


def wilson(k, n, z=1.96):
    if n == 0:
        return (float("nan"),) * 2
    p = k / n; d = 1 + z * z / n; c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (c - h, c + h)


def eer(y, s):
    o = np.argsort(-s); y = y[o]
    tp = np.cumsum(y); fp = np.cumsum(1 - y)
    fnr = 1 - tp / y.sum(); fpr = fp / (1 - y).sum()
    i = np.argmin(np.abs(fnr - fpr))
    return float((fnr[i] + fpr[i]) / 2)


def metrics(y, p, t):
    pred = p >= t
    fp = int(((pred == 1) & (y == 0)).sum()); nr = int((y == 0).sum())
    tp = int(((pred == 1) & (y == 1)).sum()); nf = int((y == 1).sum())
    return dict(thr=float(t), acc=float((pred == y).mean()), fpr=fp / nr, fpr_ci=wilson(fp, nr),
                tpr=tp / nf, n_bonafide=nr, n_spoof=nf)


def fit(a):
    import torch
    d = np.load(a.feats, allow_pickle=True)
    dev = "cuda" if torch.cuda.is_available() else "cpu"
    D = 1024 * 2
    best = None
    sets = {"L6": [0], "L12": [1], "L18": [2], "L24": [3], "L12+L18": [1, 2], "all": [0, 1, 2, 3]}
    for name, ls in sets.items():
        cols = np.concatenate([np.arange(l * D, (l + 1) * D) for l in ls])
        xtr = d["train_x"][:, cols].astype(np.float32); mu = xtr.mean(0); sd = xtr.std(0) + 1e-6
        xdv = (d["dev_x"][:, cols].astype(np.float32) - mu) / sd
        xtr = (xtr - mu) / sd
        for wd in (1e-2, 1e-3, 1e-4):
            w = train_lr(torch, dev, xtr, d["train_y"], wd)
            pd_ = sigmoid(xdv @ w[:-1] + w[-1])
            e = eer(d["dev_y"], pd_)
            print(name, wd, "dev EER", round(e, 4), flush=True)
            if best is None or e < best[0]:
                best = (e, name, ls, wd, cols, mu, sd, w)
    e, name, ls, wd, cols, mu, sd, w = best
    pdv = sigmoid(((d["dev_x"][:, cols].astype(np.float32) - mu) / sd) @ w[:-1] + w[-1])
    dy = d["dev_y"]
    real = np.sort(pdv[dy == 0])[::-1]
    k = int(np.floor(0.10 * len(real)))
    thr = float(np.nextafter(real[k], 1.0))
    out = dict(model="facebook/wav2vec2-xls-r-300m frozen, mean+std pooled, logistic head",
               layers=name, weight_decay=wd, dev_eer=e, val_threshold=thr,
               dev_fixed_0_5=metrics(dy, pdv, 0.5), dev_at_val_thr=metrics(dy, pdv, thr))
    # eval scored once, after every choice above is frozen
    pe = sigmoid(((d["eval_x"][:, cols].astype(np.float32) - mu) / sd) @ w[:-1] + w[-1])
    ey = d["eval_y"]; ea = d["eval_attack"]
    out["eval_eer"] = eer(ey, pe)
    out["eval_fixed_0_5"] = metrics(ey, pe, 0.5)
    out["eval_at_val_thr"] = metrics(ey, pe, thr)
    # per-attack subsets hold spoofs only: report detection rate (TPR) at the val threshold, no FPR
    out["eval_per_attack_tpr_at_val_thr"] = {
        str(at): dict(n_spoof=int((ea == at).sum()), tpr=float((pe[ea == at] >= thr).mean()))
        for at in sorted(set(ea)) if at != "-" and (ea == at).sum() > 0}
    json.dump(out, open(a.out, "w"), indent=1, default=float)
    np.savez(a.out.replace(".json", "_scores.npz"), dev=pdv, eval=pe, w=w, cols=cols, mu=mu, sd=sd)
    print(json.dumps({k: v for k, v in out.items() if k != "eval_per_attack_tpr_at_val_thr"}, indent=1, default=float))


def sigmoid(z):
    return 1 / (1 + np.exp(-np.clip(z, -30, 30)))


def train_lr(torch, dev, x, y, wd, epochs=200):
    X = torch.tensor(x, device=dev); Y = torch.tensor(y, dtype=torch.float32, device=dev)
    w = torch.zeros(X.shape[1] + 1, device=dev, requires_grad=True)
    opt = torch.optim.LBFGS([w], lr=1, max_iter=epochs, line_search_fn="strong_wolfe")
    def closure():
        opt.zero_grad()
        z = X @ w[:-1] + w[-1]
        loss = torch.nn.functional.binary_cross_entropy_with_logits(z, Y) + wd * (w[:-1] ** 2).sum()
        loss.backward()
        return loss
    opt.step(closure)
    return w.detach().cpu().numpy()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["extract", "fit"])
    ap.add_argument("--la"); ap.add_argument("--out"); ap.add_argument("--feats")
    a = ap.parse_args()
    extract(a) if a.cmd == "extract" else fit(a)
