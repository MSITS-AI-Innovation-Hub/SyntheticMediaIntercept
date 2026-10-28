"""End-to-end PoC pipeline: ingest -> video -> audio -> score -> report."""
from __future__ import annotations

from pathlib import Path

from . import audio as audio_mod
from . import consistency as consistency_mod
from . import ingest as ingest_mod
from . import report as report_mod
from . import scoring as scoring_mod
from . import video as video_mod


def analyze(path: str | Path, officer_context: dict | None = None,
            reports_root: str | Path = "reports") -> dict:
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(f"no such file: {path}")
    out_dir = Path(reports_root) / ingest_mod.sha256_of(path)[:12]
    record, audit = ingest_mod.ingest(path, officer_context, out_dir)
    video = video_mod.analyze_video(path, audit) \
        if record["media"].get("has_video") else \
        {"module": "video_baseline", "segments": [], "note": "no video stream"}
    audio = audio_mod.analyze_audio(path, audit) \
        if record["media"].get("has_audio") else \
        {"module": "audio_baseline", "segments": [], "note": "no audio stream"}
    confidence = scoring_mod.score(video, audio)
    consistency = consistency_mod.check(record["officer_context"], record["media"])
    report = report_mod.build_report(record, video, audio, confidence, consistency)
    files = report_mod.write_report(report, out_dir)
    audit.record("report_generated", **files)
    return {**report, "files": files}
