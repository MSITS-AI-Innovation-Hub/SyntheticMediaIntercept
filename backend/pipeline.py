"""End-to-end pipeline: ingest -> working copy -> video -> audio -> score -> report.

SWGDE 18-V-001 practice followed here: the original is hashed, a working
copy is made and hashed, hashes must match, and all analysis runs on the
working copy. The report file is hashed after it is written.

Reports of the same file share reports/<sha256[:12]>/ and one audit log.
Re-analysis moves the earlier report to previous/<time>/ rather than
overwriting it: a report may already have been disclosed.
"""
from __future__ import annotations

import os
import shutil
import time
from pathlib import Path

from . import audio as audio_mod
from . import consistency as consistency_mod
from . import ingest as ingest_mod
from . import report as report_mod
from . import scoring as scoring_mod
from . import video as video_mod
from . import visuals as visuals_mod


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


def _archive_previous(out_dir: Path) -> Path | None:
    """Move an earlier report of this file, and the visuals it refers to, to
    previous/<time it was written>/."""
    old = [out_dir / n for n in ("report.json", "report.md", "report.html", "visuals") if (out_dir / n).exists()]
    if not old:
        return None
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime(old[0].stat().st_mtime))
    dest, n = out_dir / "previous" / stamp, 1
    while dest.exists():
        n += 1
        dest = out_dir / "previous" / f"{stamp}-{n}"
    dest.mkdir(parents=True)
    for p in old:
        p.rename(dest / p.name)
    return dest


def _audio_module(work: Path, audit) -> dict:
    """Selected model: wav2vec2 XLS-R with the ASVspoof head (DEEPTRACE_AUDIO=w2v2,
    default) or baseline (heuristic). If the model cannot run (no torch, missing
    weights) the pipeline records why and uses the heuristic, which scoring
    then keeps out of the headline result. A file with no audible audio is
    the model's own result (no score), not a reason to fall back."""
    if os.environ.get("DEEPTRACE_AUDIO", "w2v2") == "w2v2":
        try:
            from . import audio_trained
            return audio_trained.analyze_audio_trained(work, audit)
        except Exception as exc:
            audit.record("audio_fallback", model="w2v2", reason=f"{type(exc).__name__}: {exc}")
    return audio_mod.analyze_audio(work, audit)


def analyze(path: str | Path, officer_context: dict | None = None,
            reports_root: str | Path = "reports") -> dict:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"no such file: {path}")
    out_dir = Path(reports_root) / ingest_mod.sha256_of(path)[:12]
    record, audit = ingest_mod.ingest(path, officer_context, out_dir)
    submitted = (officer_context or {}).get("submitted_filename")
    if submitted:  # stored under a fixed name; report the name it was submitted with
        record["stored_filename"], record["source_filename"] = record["source_filename"], submitted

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

    archived = _archive_previous(out_dir)
    if archived:
        audit.record("previous_report_archived", moved_to=str(archived.relative_to(out_dir)))

    has_video = record["media"].get("has_video")
    has_audio = record["media"].get("has_audio")
    video = _video_module(work, audit) if has_video else \
        {"module": "video", "segments": [], "note": "no video stream"}
    audio = _audio_module(work, audit) if has_audio else \
        {"module": "audio_baseline", "segments": [], "note": "no audio stream"}
    confidence = scoring_mod.score(video, audio)
    consistency = consistency_mod.check(record["officer_context"], record["media"])
    try:
        visuals = visuals_mod.make(work, record["media"], video, audio, out_dir, audit)
    except Exception as exc:  # pictures are a convenience; the analysis stands without them
        visuals = {}
        audit.record("visuals_failed", reason=f"{type(exc).__name__}: {exc}")
    report = report_mod.build_report(record, video, audio, confidence, consistency, visuals)
    files = report_mod.write_report(report, out_dir)
    audit.record("report_generated", report_json_sha256=files["report_json_sha256"], **{
        k: v for k, v in files.items() if k != "report_json_sha256"})
    return {**report, "files": files}
