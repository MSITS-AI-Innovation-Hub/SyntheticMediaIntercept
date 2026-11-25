"""Fine-tune EfficientNet-B0 (ImageNet-pretrained) on FF++ face crops.
Train on split=train, select epoch on val video-level AUC, then fit Platt
scaling on val video-level mean logits. The benchmark set is never read here."""
import argparse, csv, json, time
from pathlib import Path
import numpy as np
import torch, timm
import torch.nn as nn
from PIL import Image
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

MEAN, STD = np.array([0.485, 0.456, 0.406], np.float32), np.array([0.229, 0.224, 0.225], np.float32)


class Crops(torch.utils.data.Dataset):
    def __init__(self, root, rows, train):
        self.root, self.rows, self.train = root, rows, train
    def __len__(self):
        return len(self.rows)
    def __getitem__(self, i):
        r = self.rows[i]
        x = np.asarray(Image.open(self.root / r["crop"]).convert("RGB"), np.float32) / 255.0
        if self.train:
            if np.random.rand() < 0.5:
                x = x[:, ::-1]
            b, c = 1 + np.random.uniform(-0.1, 0.1), 1 + np.random.uniform(-0.1, 0.1)
            x = np.clip((x - x.mean()) * c + x.mean() * b, 0, 1)
        x = ((x - MEAN) / STD).transpose(2, 0, 1)
        return torch.from_numpy(np.ascontiguousarray(x)), torch.tensor(float(r["label"]))


@torch.no_grad()
def predict(model, loader, dev, amp):
    model.eval(); out = []
    for x, _ in loader:
        with torch.autocast("cuda", dtype=torch.float16, enabled=amp):
            out.append(model(x.to(dev)).float().squeeze(1).cpu())
    return torch.cat(out).numpy()


def video_scores(rows, logits):
    d = {}
    for r, l in zip(rows, logits):
        d.setdefault(r["video"], [int(r["label"]), []])[1].append(l)
    vids = sorted(d)
    return vids, np.array([d[v][0] for v in vids]), np.array([np.mean(d[v][1]) for v in vids])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True)
    ap.add_argument("--epochs", type=int, default=5)
    ap.add_argument("--batch-size", type=int, default=32)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--amp", action="store_true")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    torch.manual_seed(0); np.random.seed(0)
    dev = torch.device("cuda")
    rows = list(csv.DictReader(open(a.data / "crops.csv", newline="", encoding="utf-8")))
    tr = [r for r in rows if r["split"] == "train"]; va = [r for r in rows if r["split"] == "val"]
    print(f"train crops {len(tr)} | val crops {len(va)}", flush=True)
    mk = lambda rs, t, sh: torch.utils.data.DataLoader(Crops(a.data, rs, t), batch_size=a.batch_size,
            shuffle=sh, num_workers=a.workers, persistent_workers=a.workers > 0, pin_memory=True)
    tl, vl = mk(tr, True, True), mk(va, False, False)
    model = timm.create_model("efficientnet_b0", pretrained=True, num_classes=1).to(dev)
    opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=1e-2)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=a.epochs * len(tl))
    scaler = torch.amp.GradScaler("cuda", enabled=a.amp); lossf = nn.BCEWithLogitsLoss()
    best, log = -1, []
    a.out.parent.mkdir(parents=True, exist_ok=True)
    for ep in range(1, a.epochs + 1):
        model.train(); t0, tot = time.time(), 0.0
        for x, y in tl:
            x, y = x.to(dev, non_blocking=True), y.to(dev, non_blocking=True)
            with torch.autocast("cuda", dtype=torch.float16, enabled=a.amp):
                loss = lossf(model(x).squeeze(1).float(), y)
            opt.zero_grad(set_to_none=True); scaler.scale(loss).backward()
            scaler.step(opt); scaler.update(); sched.step(); tot += loss.item() * len(y)
        lg = predict(model, vl, dev, a.amp)
        _, yv, sv = video_scores(va, lg)
        auc_v = roc_auc_score(yv, sv); auc_f = roc_auc_score([int(r["label"]) for r in va], lg)
        log.append(dict(epoch=ep, train_loss=tot / len(tr), val_video_auc=auc_v, val_frame_auc=auc_f, secs=time.time() - t0))
        print(log[-1], f"peak_vram_gb={torch.cuda.max_memory_allocated()/1e9:.2f}", flush=True)
        if auc_v > best:
            best = auc_v; torch.save(model.state_dict(), a.out)
    model.load_state_dict(torch.load(a.out, map_location=dev))
    lg = predict(model, vl, dev, a.amp)
    _, yv, sv = video_scores(va, lg)
    lr = LogisticRegression(C=1e6).fit(sv.reshape(-1, 1), yv)
    cal = dict(coef=float(lr.coef_[0, 0]), intercept=float(lr.intercept_[0]), fitted_on="val split videos only",
               n_val_videos=int(len(yv)), best_val_video_auc=float(best), epochs=a.epochs,
               batch_size=a.batch_size, lr=a.lr, amp=a.amp, peak_vram_gb=torch.cuda.max_memory_allocated() / 1e9,
               log=log, torch=torch.__version__, timm=timm.__version__)
    a.out.with_suffix(".platt.json").write_text(json.dumps(cal, indent=2))
    print("saved", a.out, "and", a.out.with_suffix(".platt.json"))


if __name__ == "__main__":
    main()
