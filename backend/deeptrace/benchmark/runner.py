from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import platform
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

import deeptrace
from deeptrace.benchmark.metrics import evaluate
from deeptrace.detectors import Detector, DummyDetector
from deeptrace.detectors.baselines import (
    AudioBaselineDetector,
    PipelineBaselineDetector,
    VideoBaselineDetector,
)
from deeptrace.hashing import sha256_file

DETECTORS: dict[str, type[Detector]] = {
    "dummy": DummyDetector,
    "video-baseline": VideoBaselineDetector,
    "audio-baseline": AudioBaselineDetector,
    "pipeline-baseline": PipelineBaselineDetector,
}

_LABELS = {"1": 1, "synthetic": 1, "fake": 1, "0": 0, "authentic": 0, "real": 0}


def load_manifest(manifest: Path) -> list[dict]:
    rows = []
    with open(manifest, newline="", encoding="utf-8-sig") as f:
        for i, row in enumerate(csv.DictReader(f), start=2):
            try:
                label = _LABELS[row["label"].strip().lower()]
            except KeyError:
                raise ValueError(f"{manifest}:{i}: bad label {row.get('label')!r}") from None
            rows.append({**row, "path": row["path"].strip(), "label": label})
    if not rows:
        raise ValueError(f"{manifest} has no rows")
    return rows


def dataset_fingerprint(rows: list[dict], root: Path) -> tuple[str, list[str]]:
    file_hashes = [sha256_file(root / r["path"]) for r in rows]
    # Sorted so reordering the manifest does not change the fingerprint.
    lines = sorted(
        f"{r['path']}\t{r['label']}\t{h}" for r, h in zip(rows, file_hashes)
    )
    digest = hashlib.sha256("\n".join(lines).encode()).hexdigest()
    return digest, file_hashes


# deploy/gpu_job.py ships the code without .git and writes the commit it packaged here.
JOB_COMMIT = Path(__file__).resolve().parents[3] / "JOB_COMMIT"


def _git_commit() -> str | None:
    commit = _repo_commit()
    if commit is None and JOB_COMMIT.is_file():
        commit = JOB_COMMIT.read_text().strip() or None
    return commit


def _repo_commit() -> str | None:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=Path(__file__).parent,
            capture_output=True,
            text=True,
            timeout=5,
        )
        if out.returncode != 0:
            return None
        dirty = subprocess.run(
            ["git", "status", "--porcelain"],
            cwd=Path(__file__).parent,
            capture_output=True,
            text=True,
            timeout=5,
        ).stdout.strip()
        return out.stdout.strip() + ("-dirty" if dirty else "")
    except (OSError, subprocess.SubprocessError):
        return None


def _json_safe(obj):
    # JSON has no NaN or infinity.
    if isinstance(obj, float) and not math.isfinite(obj):
        return None
    if isinstance(obj, dict):
        return {k: _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_json_safe(v) for v in obj]
    return obj


def run_benchmark(
    detector: Detector,
    manifest: Path,
    threshold: float = 0.5,
    seed: int = 0,
    n_boot: int = 2000,
    dataset_name: str | None = None,
) -> dict:
    manifest = Path(manifest)
    root = manifest.parent
    rows = load_manifest(manifest)
    started = datetime.now(timezone.utc)
    fingerprint, file_hashes = dataset_fingerprint(rows, root)

    items, failures = [], []
    for row, fh in zip(rows, file_hashes):
        try:
            result = detector.detect(root / row["path"])
        except Exception as exc:
            # Kept in the record, not silently dropped: metrics cover scored
            # items only, so the failure count has to be reported with them.
            failures.append(
                {
                    "path": row["path"],
                    "sha256": fh,
                    "label": row["label"],
                    "error": f"{type(exc).__name__}: {exc}",
                }
            )
            continue
        extra = {k: v for k, v in row.items() if k not in ("path", "label")}
        items.append(
            {
                # Extra manifest columns first, so a column named e.g. "score"
                # cannot overwrite the detector's output.
                **extra,
                "path": row["path"],
                "sha256": fh,
                "label": row["label"],
                "score": result.score,
            }
        )
    if not items:
        raise RuntimeError(f"{detector.identifier} failed on all {len(rows)} items")

    y = np.array([it["label"] for it in items])
    s = np.array([it["score"] for it in items])
    metrics = evaluate(y, s, threshold=threshold, n_boot=n_boot, seed=seed)

    return _json_safe(
        {
            "schema_version": "benchmark-run/3",
            "run_id": str(uuid.uuid4()),
            "started_utc": started.isoformat(),
            "finished_utc": datetime.now(timezone.utc).isoformat(),
            "detector": {
                "name": detector.name,
                "version": detector.version,
                "modality": detector.modality.value,
            },
            "dataset": {
                "name": dataset_name or manifest.stem,
                "manifest": str(manifest),
                "manifest_sha256": sha256_file(manifest),
                "fingerprint_sha256": fingerprint,
                "n_items": len(rows),
                "n_scored": len(items),
                "n_failed": len(failures),
            },
            "config": {"threshold": threshold, "seed": seed, "n_boot": n_boot},
            "environment": {
                "deeptrace_version": deeptrace.__version__,
                "git_commit": _git_commit(),
                "python": sys.version.split()[0],
                "platform": platform.platform(),
                "numpy": np.__version__,
            },
            "metrics": metrics,
            "items": items,
            "failures": failures,
        }
    )


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description="Run a DeepTrace benchmark.")
    p.add_argument("--manifest", required=True, type=Path)
    p.add_argument("--detector", default="dummy", choices=sorted(DETECTORS))
    p.add_argument("--threshold", type=float, default=0.5)
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--n-boot", type=int, default=2000)
    p.add_argument("--dataset-name")
    p.add_argument("--out", type=Path, default=Path("runs"))
    args = p.parse_args(argv)

    record = run_benchmark(
        DETECTORS[args.detector](),
        args.manifest,
        threshold=args.threshold,
        seed=args.seed,
        n_boot=args.n_boot,
        dataset_name=args.dataset_name,
    )
    args.out.mkdir(parents=True, exist_ok=True)
    out_file = args.out / f"{record['run_id']}.json"
    out_file.write_text(json.dumps(record, indent=2), encoding="utf-8")

    m = record["metrics"]
    print(f"run {record['run_id']} -> {out_file}")
    if record["failures"]:
        print(f"  FAILED   {len(record['failures'])} of {record['dataset']['n_items']} items "
              f"(excluded from metrics, listed under 'failures')")
    print(f"  accuracy {m['accuracy']['estimate']:.3f} "
          f"[{m['accuracy']['lower']:.3f}, {m['accuracy']['upper']:.3f}]")
    if m["fpr"]["estimate"] is not None:
        print(f"  FPR      {m['fpr']['estimate']:.3f} "
              f"[{m['fpr']['lower']:.3f}, {m['fpr']['upper']:.3f}]")
    if m["roc_auc"]:
        print(f"  AUC      {m['roc_auc']['estimate']:.3f} "
              f"[{m['roc_auc']['lower']:.3f}, {m['roc_auc']['upper']:.3f}]")
    if m["eer"] is not None:
        print(f"  EER      {m['eer']:.3f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
