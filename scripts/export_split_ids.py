"""Export the train/val video lists and check that no test video or identity was used for training.

Reads the files the training scripts read:
  data/processed/mixed_faces/crops.csv  FF++, DFD and RTFS-10k train/val (b3, b3v2, b4 and the CLIP head)
  data/processed/ffpp_faces/crops.csv   FF++ train/val for the EfficientNet-B0 model
  data/raw/ffpp_train/labels.csv        FF++ source and target identity per video
  the test manifests (FF++ and DFD, RTFS-10k, SDFVD, Celeb-DF v2)
  data/processed/clip_feats_ml.npz      CLIP features, if numpy is installed (to confirm the CLIP head
                                        used the same lists)

Writes docs/benchmarks/split_ids/<set>_<split>.txt (one video per line, sorted) and
disjointness_check.json. Identity means the FF++ source or target ID, the DFD actor, and the RTFS-10k
YouTube ID (the units the split was made on, see docs/week5-evaluation-protocol.md).
Exit status 1 if any overlap is found.

Run from the repo root:  python scripts/export_split_ids.py
"""
import csv
import hashlib
import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/benchmarks/split_ids"
SLUG = {"FF++": "ffpp", "DFD": "dfd", "RTFS-10k": "rtfs10k", "SDFVD": "sdfvd", "CelebDF-v2": "celebdf"}
TEST_MANIFESTS = {
    "FF++": "docs/benchmarks/ffpp_c23_subset_manifest.csv",
    "DFD": "data/raw/dfd_split/test_manifest.csv",
    "RTFS-10k": "data/raw/rtfs/test_manifest.csv",
    "SDFVD": "data/raw/sdfvd/test_manifest.csv",
    "CelebDF-v2": "data/raw/celebdf_v2/test_manifest.csv",
}


def rows(rel):
    with open(ROOT / rel, newline="", encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def strip(ds, video):
    return video[len(ds) + 1:] if video.startswith(ds + ":") else video


def name_of(p):
    return p.replace("\\", "/").rsplit("/", 1)[-1]


def identities(ds, r):
    """Identity tokens for one manifest row (empty set where the set has no identity notion)."""
    if ds == "FF++":
        return {x for x in (r.get("source_id", ""), r.get("target_id", "")) if x}
    if ds == "DFD":
        return {t for t in r["group"].split("_") if t}
    if ds == "RTFS-10k":
        return {r["group"]}
    return set()


def write_list(name, items, lists):
    OUT.mkdir(parents=True, exist_ok=True)
    p = OUT / name
    p.write_text("".join(f"{x}\n" for x in sorted(items)), encoding="utf-8", newline="\n")
    lists[name] = {"videos": len(items), "sha256": sha256(p)}


def main():
    lists, sources = {}, {}
    for rel in ["data/processed/mixed_faces/crops.csv", "data/processed/ffpp_faces/crops.csv",
                "data/raw/ffpp_train/labels.csv", *TEST_MANIFESTS.values()]:
        sources[rel] = sha256(ROOT / rel)

    # Training and validation videos (and their identities) per dataset.
    tv = {}  # (dataset, split) -> {video: set(identities)}
    for r in rows("data/processed/mixed_faces/crops.csv"):
        ds = r["dataset"]
        tv.setdefault((ds, r["split"]), {}).setdefault(strip(ds, r["video"]), set()).update(identities(ds, r))
    # FF++ identities come from the label file, which has source and target per video.
    ffpp_lab = {r["path"]: identities("FF++", r) for r in rows("data/raw/ffpp_train/labels.csv")}
    for split in ("train", "val"):
        for v in tv[("FF++", split)]:
            tv[("FF++", split)][v] = ffpp_lab.get(v, set())
    ffpp_missing = sorted(set().union(*[set(tv[("FF++", s)]) for s in ("train", "val")]) - set(ffpp_lab))

    for (ds, split), vids in sorted(tv.items()):
        write_list(f"{SLUG[ds]}_{split}.txt", vids, lists)
    eff = {}
    for r in rows("data/processed/ffpp_faces/crops.csv"):
        eff.setdefault(r["split"], set()).add(r["video"])
    for split, vids in sorted(eff.items()):
        write_list(f"ffpp_effnet_b0_{split}.txt", vids, lists)

    # Test sets.
    tests = {}
    for ds, rel in TEST_MANIFESTS.items():
        t = rows(rel)
        tests[ds] = {"paths": {r["path"] for r in t}, "ids": set().union(*[identities(ds, r) for r in t]) if t else set()}
        write_list(f"{SLUG[ds]}_{'dev' if ds == 'SDFVD' else 'test'}.txt", tests[ds]["paths"], lists)

    all_tv_paths = {v for vids in tv.values() for v in vids} | {v for s in eff.values() for v in s}
    all_tv_names = {name_of(p) for p in all_tv_paths}
    checks = []
    for ds, t in tests.items():
        same_ds_tv = {v for (d, _), vids in tv.items() if d == ds for v in vids}
        same_ds_ids = {i for (d, _), vids in tv.items() if d == ds for ids in vids.values() for i in ids}
        by_path = sorted(t["paths"] & all_tv_paths)
        by_name = sorted({name_of(p) for p in t["paths"]} & all_tv_names)
        entry = {"test_set": ds, "test_videos": len(t["paths"]),
                 "same_path_in_any_train_or_val": {"count": len(by_path), "examples": by_path[:10]},
                 "same_file_name_in_any_train_or_val": {"count": len(by_name), "examples": by_name[:10]}}
        if ds in ("FF++", "DFD", "RTFS-10k"):
            shared = sorted(t["ids"] & same_ds_ids)
            entry["identity_unit"] = {"FF++": "source/target ID", "DFD": "actor", "RTFS-10k": "YouTube ID"}[ds]
            entry["test_identities"] = len(t["ids"])
            entry["train_val_identities"] = len(same_ds_ids)
            entry["identities_in_both"] = {"count": len(shared), "examples": shared[:20]}
        checks.append(entry)

    clip = {"checked": False}
    npz_path = ROOT / "data/processed/clip_feats_ml.npz"
    try:
        import numpy as np
        d = np.load(npz_path, allow_pickle=True)
        got = {(str(a), str(b), str(c)) for a, b, c in zip(d["dataset"], d["split"], d["video"])}
        want = {(ds, sp, f"{ds}:{v}") for (ds, sp), vids in tv.items() for v in vids}
        got_tv = {x for x in got if x[1] in ("train", "val")}
        clip = {"checked": True, "features_file_sha256": sha256(npz_path),
                "train_val_videos_in_features": len(got_tv), "train_val_videos_in_lists": len(want),
                "identical": got_tv == want, "extra_in_features": sorted(got_tv - want)[:5],
                "missing_from_features": sorted(want - got_tv)[:5],
                "other_splits_in_features": sorted({(x[0], x[1]) for x in got - got_tv})}
    except Exception as e:  # numpy or the features file is not available
        clip["reason"] = f"{type(e).__name__}: {e}"

    problems = [c["test_set"] for c in checks
                if c["same_path_in_any_train_or_val"]["count"] or c["same_file_name_in_any_train_or_val"]["count"]
                or c.get("identities_in_both", {}).get("count")]
    try:
        commit = subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    except OSError:
        commit = ""
    result = {"generated_by": "scripts/export_split_ids.py", "generated_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
              "git_commit": commit, "source_files_sha256": sources, "lists": lists,
              "ffpp_train_val_videos_without_identity_record": ffpp_missing[:10],
              "checks": checks, "clip_head_uses_same_lists": clip,
              "verdict": "no overlap found" if not problems else f"OVERLAP in: {', '.join(problems)}"}
    (OUT / "disjointness_check.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps({k: result[k] for k in ("verdict",)}, indent=2))
    for c in checks:
        print(c["test_set"], "videos", c["test_videos"], "| same path", c["same_path_in_any_train_or_val"]["count"],
              "| same name", c["same_file_name_in_any_train_or_val"]["count"],
              "| shared identities", c.get("identities_in_both", {}).get("count", "n/a"))
    print("clip head lists identical:", clip.get("identical", clip.get("reason")))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
