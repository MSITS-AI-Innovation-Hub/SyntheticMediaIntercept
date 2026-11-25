"""Extract frozen multi-layer CLIP ViT-L/14 CLS features (layers 8,12,16,20,24) for every train/val crop plus SDFVD face crops.
Used for leave-one-source-out generalisation experiments (no test crops are ever read)."""
import csv, sys, time
from pathlib import Path
import cv2, numpy as np, torch
from transformers import CLIPModel
sys.path.insert(0, "scripts")
from deeptrace_face import FaceCropper
dev = "cuda"; LAYERS = (8, 12, 16, 20, 24)
model = CLIPModel.from_pretrained("openai/clip-vit-large-patch14",
                                  revision="32bd64288804d66eefd0ccbe215aa642df71cc41",  # pinned
                                  torch_dtype=torch.float16).to(dev).eval()
MEAN = np.array([0.48145466, 0.4578275, 0.40821073], np.float32); STD = np.array([0.26862954, 0.26130258, 0.27577711], np.float32)
def prep(bgr):
    x = cv2.cvtColor(cv2.resize(bgr, (224, 224), interpolation=cv2.INTER_AREA), cv2.COLOR_BGR2RGB).astype(np.float32) / 255
    return torch.from_numpy(((x - MEAN) / STD).transpose(2, 0, 1))

root = Path("data/processed/mixed_faces")
rows = [r for r in csv.DictReader(open(root / "crops.csv", newline="", encoding="utf-8")) if r["split"] in ("train", "val")]
items = [(root / r["crop"], r["label"], r["dataset"], r["split"], r["video"], r["method"]) for r in rows]
# SDFVD: 8 face crops per video, dataset 'SDFVD', split 'dev' (diagnosed on, so never an untouched test set)
fc = FaceCropper(size=256, margin=1.3)
sd = list(csv.DictReader(open("data/raw/sdfvd/test_manifest.csv", encoding="utf-8-sig")))
sd_imgs = []
for r in sd:
    for k, c in enumerate(fc.crops(Path("data/raw/sdfvd") / r["path"], 8)):
        sd_imgs.append((c, r["label"], "SDFVD", "dev", "SDFVD:" + r["path"], r["method"]))
print("train/val crops", len(items), "| SDFVD crops", len(sd_imgs), flush=True)

class DS(torch.utils.data.Dataset):
    def __len__(self): return len(items) + len(sd_imgs)
    def __getitem__(self, i):
        if i < len(items): img = cv2.imread(str(items[i][0]))
        else: img = sd_imgs[i - len(items)][0]
        return prep(img)
dl = torch.utils.data.DataLoader(DS(), batch_size=128, num_workers=0, shuffle=False)
feats, t0 = [], time.time()
with torch.no_grad():
    for b, x in enumerate(dl):
        hs = model.vision_model(pixel_values=x.to(dev).half(), output_hidden_states=True).hidden_states; f = torch.cat([torch.nn.functional.layer_norm(hs[L][:, 0].float(), (1024,)) for L in LAYERS], 1)
        feats.append(f.float().cpu().numpy().astype(np.float16))
        if b % 25 == 0: print(f"  batch {b}/{len(dl)}  {time.time()-t0:.0f}s", flush=True)
F = np.concatenate(feats); meta = items + [(None,) + m[1:] for m in sd_imgs]
np.savez("data/processed/clip_feats_ml.npz", feats=F, label=np.array([int(m[1]) for m in meta]), dataset=np.array([m[2] for m in meta]),
         split=np.array([m[3] for m in meta]), video=np.array([m[4] for m in meta]), method=np.array([m[5] for m in meta]))
print("saved", F.shape, flush=True)




