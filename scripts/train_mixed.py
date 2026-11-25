"""Train on pooled sources; select epoch, Platt map and operating threshold on pooled
VAL only (protocol: docs/week5-evaluation-protocol.md). Test sets are never read here."""
import argparse, csv, json, random, time
from pathlib import Path
import cv2, numpy as np, timm, torch, torch.nn as nn
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
import sys; sys.path.insert(0, str(Path(__file__).resolve().parent))
import dt_common as C


class Crops(torch.utils.data.Dataset):
    def __init__(self, root, rows, train): self.root, self.rows, self.train = root, rows, train
    def __len__(self): return len(self.rows)
    def __getitem__(self, i):
        r = self.rows[i]; img = cv2.imread(str(self.root / r["crop"]))
        x = C.train_prep(img) if self.train else C.eval_prep(img)
        return torch.from_numpy(x), torch.tensor(float(r["label"]))


@torch.no_grad()
def predict(model, loader, dev):
    model.eval(); out = []
    for x, _ in loader:
        with torch.autocast("cuda", dtype=torch.float16):
            out.append(torch.nan_to_num(model(x.to(dev)).float().squeeze(1), nan=0.0, posinf=30.0, neginf=-30.0).cpu())
    return torch.cat(out).numpy()


def per_video(rows, logits):
    d = {}
    for r, l in zip(rows, logits):
        e = d.setdefault(r["video"], [int(r["label"]), r["dataset"], []]); e[2].append(l)
    k = sorted(d)
    return k, np.array([d[v][0] for v in k]), np.array([d[v][1] for v in k]), np.array([np.mean(d[v][2]) for v in k])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", type=Path, required=True); ap.add_argument("--arch", default="efficientnet_b0")
    ap.add_argument("--epochs", type=int, default=8); ap.add_argument("--batch-size", type=int, default=32)
    ap.add_argument("--lr", type=float, default=1e-4); ap.add_argument("--workers", type=int, default=8)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--exclude", nargs="*", default=[], help="datasets held out entirely (leave-one-source-out)")
    a = ap.parse_args()
    random.seed(0); np.random.seed(0); torch.manual_seed(0)
    dev = torch.device("cuda")
    rows = list(csv.DictReader(open(a.data / "crops.csv", newline="", encoding="utf-8")))
    tr = [r for r in rows if r["split"] == "train" and r["dataset"] not in a.exclude]; va = [r for r in rows if r["split"] == "val" and r["dataset"] not in a.exclude]
    ho = [r for r in rows if r["dataset"] in a.exclude]
    cell = {}
    for r in tr: cell[(r["dataset"], r["label"])] = cell.get((r["dataset"], r["label"]), 0) + 1
    print("train cells (dataset,label):crops", cell, "| val crops", len(va), flush=True)
    w = [1.0 / cell[(r["dataset"], r["label"])] for r in tr]
    sampler = torch.utils.data.WeightedRandomSampler(w, num_samples=len(tr), replacement=True)
    mk = lambda rs, t, **k: torch.utils.data.DataLoader(Crops(a.data, rs, t), batch_size=a.batch_size,
            num_workers=a.workers, persistent_workers=True, pin_memory=True, **k)
    tl, vl = mk(tr, True, sampler=sampler), mk(va, False, shuffle=False)
    model = timm.create_model(a.arch, pretrained=True, num_classes=1).to(dev)
    opt = torch.optim.AdamW(model.parameters(), lr=a.lr, weight_decay=1e-2)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=a.epochs * len(tl))
    scaler = torch.amp.GradScaler("cuda"); lossf = nn.BCEWithLogitsLoss()
    best, log = -1, []; a.out.parent.mkdir(parents=True, exist_ok=True)
    for ep in range(1, a.epochs + 1):
        model.train(); t0, tot, skipped = time.time(), 0.0, 0
        for x, y in tl:
            x, y = x.to(dev, non_blocking=True), y.to(dev, non_blocking=True)
            with torch.autocast("cuda", dtype=torch.float16):
                loss = lossf(model(x).squeeze(1).float(), y)
            if not torch.isfinite(loss): skipped += 1; continue
            opt.zero_grad(set_to_none=True); scaler.scale(loss).backward()
            scaler.unscale_(opt); torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            scaler.step(opt); scaler.update(); sched.step()
            tot += loss.item() * len(y)
        lg = predict(model, vl, dev); _, yv, dv, sv = per_video(va, lg)
        auc = roc_auc_score(yv, sv)
        per = {d: round(roc_auc_score(yv[dv == d], sv[dv == d]), 4) for d in sorted(set(dv))}
        log.append(dict(epoch=ep, train_loss=tot / len(tr), val_video_auc=auc, per_source_val_auc=per, secs=time.time() - t0, skipped_nonfinite=skipped))
        print(log[-1], f"peak_vram_gb={torch.cuda.max_memory_allocated()/1e9:.2f}", flush=True)
        if auc > best: best = auc; torch.save(model.state_dict(), a.out)
    model.load_state_dict(torch.load(a.out, map_location=dev))
    lg = predict(model, vl, dev); _, yv, dv, sv = per_video(va, lg)
    lr = LogisticRegression(C=1e6).fit(sv.reshape(-1, 1), yv)
    p = lr.predict_proba(sv.reshape(-1, 1))[:, 1]
    real = np.sort(p[yv == 0])[::-1]; k = int(np.floor(0.10 * len(real)))
    thr = float(np.nextafter(real[k], 1.0))      # score >= thr flags; at most k val reals do
    pred = p >= thr
    val_at_thr = {"pooled": {"fpr": float(pred[yv == 0].mean()), "tpr": float(pred[yv == 1].mean()),
                             "accuracy": float((pred == yv).mean()), "n": int(len(yv))}}
    for d in sorted(set(dv)):
        m = dv == d
        val_at_thr[d] = {"fpr": float(pred[m & (yv == 0)].mean()), "tpr": float(pred[m & (yv == 1)].mean()),
                         "accuracy": float((pred[m] == yv[m]).mean()), "n": int(m.sum())}
    cfg = dict(arch=a.arch, input=C.OUT, store=C.STORE, eval_frac=C.EVAL_FRAC, coef=float(lr.coef_[0, 0]),
               intercept=float(lr.intercept_[0]), threshold_val_fpr10=thr, fitted_on="pooled val videos only",
               n_val_videos=int(len(yv)), best_val_video_auc=float(best), val_at_threshold=val_at_thr,
               epochs=a.epochs, batch_size=a.batch_size, lr=a.lr, peak_vram_gb=torch.cuda.max_memory_allocated() / 1e9,
               train_cells={f"{d}|{l}": c for (d, l), c in cell.items()}, log=log, torch=torch.__version__, timm=timm.__version__)
    a.out.with_suffix(".cfg.json").write_text(json.dumps(cfg, indent=2))
    if a.exclude:
        hl = mk(ho, False, shuffle=False); k, yh, dh, sh = per_video(ho, predict(model, hl, dev))
        json.dump(dict(videos=list(k), label=yh.tolist(), dataset=[str(x) for x in dh], logit=sh.tolist(), coef=cfg["coef"],
                       intercept=cfg["intercept"], thr=thr, excluded=a.exclude), open(a.out.with_suffix(".heldout.json"), "w"))
    print("saved", a.out, "| val thr", round(thr, 4), "| val@thr", json.dumps(val_at_thr))


if __name__ == "__main__":
    main()
