"""Ingest and audit trail for DeepTrace (PoC v2.0).

Every file is hashed at ingest and every processing step is appended to an
append-only JSONL audit log. Nothing here alters the source file, and no
real case media is ever committed to the repository.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import time
from pathlib import Path

MODEL_VERSIONS = {
    "video_baseline": "video-baseline-0.1",
    "video_trained": "see modules in report (weights hash recorded in audit log)",
    "audio_baseline": "audio-baseline-0.1",
    "audio_trained": "see modules in report (head hash and backbone revision recorded in audit log)",
    "scoring": "scoring-0.2",
    "report": "report-3.0",
}


def sha256_of(path: Path) -> str:
    digest = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def probe(path: Path) -> dict:
    """Media metadata via ffprobe. Returns {} if probing fails."""
    try:
        out = subprocess.run(
            ["ffprobe", "-v", "quiet", "-print_format", "json",
             "-show_format", "-show_streams", str(path)],
            capture_output=True, text=True, timeout=60, check=True,
        )
        data = json.loads(out.stdout)
    except Exception:
        return {}
    streams = data.get("streams", [])
    return {
        "format": data.get("format", {}).get("format_name"),
        "duration_seconds": float(data["format"]["duration"])
        if data.get("format", {}).get("duration") else None,
        "has_video": any(s.get("codec_type") == "video" for s in streams),
        "has_audio": any(s.get("codec_type") == "audio" for s in streams),
        "video_codec": next((s.get("codec_name") for s in streams
                             if s.get("codec_type") == "video"), None),
        "audio_codec": next((s.get("codec_name") for s in streams
                             if s.get("codec_type") == "audio"), None),
    
        "tags": {k.lower(): str(v) for k, v in {**data.get("format", {}).get("tags", {}), **next((s.get("tags", {}) for s in streams if s.get("codec_type") == "video"), {})}.items()},
    }


class AuditLog:
    """Append-only log. Each entry is one JSON object per line."""

    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def record(self, event: str, **fields) -> dict:
        entry = {"timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                 "event": event, **fields}
        with open(self.path, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(entry, sort_keys=True) + "\n")
        return entry


def ingest(path: Path, officer_context: dict | None, out_dir: Path) -> dict:
    """Hash the file, probe it, and open its audit log. Returns the record."""
    out_dir.mkdir(parents=True, exist_ok=True)
    record = {
        "source_filename": path.name,
        "size_bytes": path.stat().st_size,
        "sha256": sha256_of(path),
        "media": probe(path),
        "officer_context": officer_context or {},
        "model_versions": MODEL_VERSIONS,
    }
    audit = AuditLog(out_dir / "audit.jsonl")
    audit.record("ingest", sha256=record["sha256"],
                 size_bytes=record["size_bytes"], **record["media"])
    if officer_context:
        audit.record("officer_context_recorded",
                     fields=sorted(officer_context.keys()))
    return record, audit
