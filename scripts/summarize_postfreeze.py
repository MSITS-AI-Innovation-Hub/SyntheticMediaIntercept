"""Turn post-freeze run records into docs/benchmarks/post_freeze_results.json.

Reads the run records written by run_clip_benchmark.py and run_audio_benchmark.py
(docs/post-freeze-evaluation-protocol.md) and writes every figure in the shape the
report's known-error-rate tables use, each traced to its run ID and commit. The
frozen docs/benchmarks/validation_summary.json is never touched; the report adds
this file as a separate, dated section.

  python scripts/summarize_postfreeze.py RUNS_DIR [RUNS_DIR ...] [--out FILE]

Reviewed conclusions, written by a person after reading the figures, are taken from
docs/benchmarks/post_freeze_conclusions.txt (one paragraph per conclusion).
"""
import argparse, json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONCLUSIONS = ROOT / "docs" / "benchmarks" / "post_freeze_conclusions.txt"
SETS = {  # dataset-name prefix -> (section, label shown in the report)
    "RTFS-10k-test": ("video_robustness_fixed_0_5", "RTFS-10k test (the frozen test set, 100 real + 100 fake)"),
    "SDFVD": ("video_robustness_fixed_0_5", "SDFVD (development data, 53 real + 53 fake)"),
    "InTheWild": ("audio_test_sets_fixed_0_5", "In-the-Wild (real-world speech of public figures)"),
    "InTheWild-sample2000": ("audio_field_conditions_fixed_0_5", "In-the-Wild sample (2,000 clips, seed 1)"),
    "ASVspoof2021-DF-eval-sample20000": ("audio_test_sets_fixed_0_5",
                                         "ASVspoof 2021 DF eval sample (20,000 trials, seed 0; MP3/M4A/OGG codecs)"),
}
CONDITIONS = {
    "original": "Original", "480p_crf30": "480p, H.264 CRF 30", "360p_crf38": "360p, H.264 CRF 38",
    "low_light_noise": "Low light with sensor noise", "motion_blur": "Motion blur", "15fps": "15 frames per second",
    "telephone_8k": "Telephone band (8 kHz)", "noise_10db": "White noise at 10 dB SNR", "echo": "Room echo",
    "opus_16k": "Opus at 16 kbit/s",
}


def row(m: dict) -> dict:
    r = lambda x: None if x is None or x != x else round(x, 4)  # noqa: E731  (x != x: NaN)
    out = {"n": m["n"], "n_real": m["n_authentic"], "n_fake": m["n_synthetic"],
           "accuracy": r(m["accuracy"]["estimate"]), "accuracy_ci95": [r(m["accuracy"]["lower"]), r(m["accuracy"]["upper"])],
           "fpr": r(m["fpr"]["estimate"]), "fpr_ci95": [r(m["fpr"]["lower"]), r(m["fpr"]["upper"])],
           "tpr": r(m["tpr"]["estimate"])}
    if m.get("roc_auc"):
        out["auc"] = r(m["roc_auc"]["estimate"])
    if m.get("eer") is not None:
        out["eer"] = r(m["eer"])
    return out


def job_commits(run_dirs: list[Path]) -> dict:
    """Record file name -> (job, commit) from each runs dir's jobs.json. Records written on a
    job instance have no git checkout, so their own git_commit is empty; the job's is not."""
    out = {}
    for d in run_dirs:
        f = Path(d) / "jobs.json"
        for job in (json.loads(f.read_text())["jobs"] if f.exists() else []):
            out.update({name: (job["job"], job["git_commit"]) for name in job["records"]})
    return out


def summarize(run_dirs: list[Path]) -> dict:
    out = {"status": "post_freeze_2026-11-26",
           "note": ("Added after the 2026-11-26 freeze under docs/post-freeze-evaluation-protocol.md, which was "
                    "written before these runs. Each set and condition was scored once; the frozen figures are "
                    "unchanged."),
           "sources": {}}
    jobs = job_commits(run_dirs)
    for path in sorted(p for d in run_dirs for p in Path(d).glob("*.json") if p.name != "jobs.json"):
        rec = json.loads(path.read_text())
        name = rec.get("dataset", {}).get("name", "")
        set_name, _, cond = name.partition("__")
        if set_name not in SETS or "metrics" not in rec:
            continue
        section, label = SETS[set_name]
        entry = row(rec["metrics"])
        entry["failed"] = rec["dataset"].get("n_failed", 0)
        key = CONDITIONS.get(cond, cond) if cond else "All clips"
        out.setdefault(section, {}).setdefault(label, {})[key] = entry
        for col, groups in (rec.get("metrics_by_group") or {}).items():
            out.setdefault("audio_breakdowns_fixed_0_5", {}).setdefault(label, {})[col] = {
                value: row(m) for value, m in groups.items()}
        job, commit = jobs.get(path.name, (None, None))
        out["sources"][name] = {"run_id": rec.get("run_id"), "record": path.name, "job": job,
                                "git_commit": rec.get("environment", {}).get("git_commit") or commit,
                                "detector": rec.get("detector", {})}
    if CONCLUSIONS.exists():
        out["conclusions"] = [" ".join(p.split()) for p in CONCLUSIONS.read_text().split("\n\n") if p.strip()]
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("runs", nargs="+", type=Path)
    ap.add_argument("--out", type=Path, default=ROOT / "docs" / "benchmarks" / "post_freeze_results.json")
    a = ap.parse_args()
    result = summarize(a.runs)
    a.out.write_text(json.dumps(result, indent=1) + "\n")
    print("wrote", a.out, "with", len(result["sources"]), "runs")
