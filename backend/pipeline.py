"""End-to-end pipeline: ingest -> working copy -> video -> audio -> score -> report.

SWGDE 18-V-001 practice followed here: the original is hashed, a working
copy is made and hashed, hashes must match, and all analysis runs on the
working copy. The report file is hashed after it is written.
"""
from __future__ import annotations

import os
import shutil
from pathlib import Path

from . import audio as audio_mod
from . import consistency as consistency_mod
from . import ingest as ingest_mod
from . import report as report_mod
from . import scoring as scoring_mod
from . import video as video_mod


def _video_module(work: Path, audit) -> dict:
    """Selected model: multi-layer CLIP head (DEEPTRACE_VIDEO=clip, default).
    Alternatives: cnn (EfficientNet-B3 b3v2) or baseline (heuristic). If the
    chosen model cannot score the file (no face, missing weights, no torch),
    the pipeline records why and falls back to the next one."""
    order = {"clip": ["clip", "cnn", "baseline"], "cnn": ["cnn", "baseline"],
             "baseline": ["baseline"]}[os.environ.get("DEEPTRACE_VIDEO", "clip")]
    for name in order:
        if name == "baseline":
            return video_mod.analyze_video(work, audit)
        try:
            if name == "clip":
                from . import video_clip
                result = video_clip.analyze_video_clip(work, audit)
            else:
                from . import video_trained
                result = video_trained.analyze_video_trained(work, audit)
            if result["segments"]:
                return result
            audit.record("video_fallback", model=name, reason=result.get("note", "no segments"))
        except Exception as exc:
            audit.record("video_fallback", model=name, reason=f"{type(exc).__name__}: {exc}")
    return video_mod.analyze_video(work, audit)


def analyze(path: str | Path, officer_context: dict | None = None,
            reports_root: str | Path = "reports") -> dict:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"no such file: {path}")
    out_dir = Path(reports_root) / ingest_mod.sha256_of(path)[:12]
    record, audit = ingest_mod.ingest(path, officer_context, out_dir)

    work_dir = out_dir / "working_copy"
    work_dir.mkdir(parents=True, exist_ok=True)
    work = work_dir / path.name
    shutil.copyfile(path, work)
    work_sha = ingest_mod.sha256_of(work)
    record["working_copy_sha256"] = work_sha
    record["working_copy_matches_original"] = work_sha == record["sha256"]
    audit.record("working_copy_created", sha256=work_sha,
                 matches_original=record["working_copy_matches_original"])
    if not record["working_copy_matches_original"]:
        raise RuntimeError("working copy hash differs from original; aborting")

    has_video = record["media"].get("has_video")
    has_audio = record["media"].get("has_audio")
    video = _video_module(work, audit) if has_video else \
        {"module": "video", "segments": [], "note": "no video stream"}
    audio = audio_mod.analyze_audio(work, audit) if has_audio else \
        {"module": "audio_baseline", "segments": [], "note": "no audio stream"}
    confidence = scoring_mod.score(video, audio)
    consistency = consistency_mod.check(record["officer_context"], record["media"])
    report = report_mod.build_report(record, video, audio, confidence, consistency)
    files = report_mod.write_report(report, out_dir)
    audit.record("report_generated", report_json_sha256=files["report_json_sha256"], **{
        k: v for k, v in files.items() if k != "report_json_sha256"})
    return {**report, "files": files}
