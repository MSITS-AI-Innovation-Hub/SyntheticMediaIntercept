"""A copy of the examined file that a browser can play, kept next to its report.

Viewing only. The analysis always runs on the hash-verified working copy; this copy is made
afterwards, from that working copy, and its hash goes in the file's audit log like any other
derivative. When browsers can already play the file it is copied byte for byte. Otherwise it is
converted to H.264 video and AAC audio in an MP4 (or AAC in an M4A for sound only), and the page
says so.
"""
from __future__ import annotations

import json
import re
import shutil
import subprocess
from pathlib import Path

from .ingest import sha256_of

DIR = "playback"
MAX_SECONDS = 600  # a longer file plays its first ten minutes; the analysis is unaffected

# (extension, codec) pairs that Chrome, Firefox and Safari on iPhone all play as they are.
VIDEO_AS_IS = {(".mp4", "h264"), (".mov", "h264")}
VIDEO_AUDIO_OK = {None, "aac", "mp3"}
AUDIO_AS_IS = {(".mp3", "mp3"), (".m4a", "aac"), (".wav", "pcm_s16le"), (".wav", "pcm_s24le"), (".wav", "pcm_u8")}
MIME = {".mp4": "video/mp4", ".mov": "video/mp4", ".m4a": "audio/mp4", ".mp3": "audio/mpeg", ".wav": "audio/wav"}


def find(report_dir: Path) -> dict | None:
    """The playback copy's record (written by make), or None when there is none."""
    meta = report_dir / DIR / "playback.json"
    try:
        info = json.loads(meta.read_text())
    except (OSError, ValueError):
        return None
    name = str(info.get("file", ""))
    if not re.fullmatch(r"playback\.(mp4|mov|m4a|mp3|wav)", name) or info.get("mime") not in MIME.values():
        return None
    path = report_dir / DIR / name
    return {**info, "path": path} if path.is_file() else None


def _convert(src: Path, dst: Path, video: bool) -> None:
    args = ["ffmpeg", "-v", "error", "-y", "-i", str(src), "-t", str(MAX_SECONDS)]
    if video:
        # Even dimensions, at most 1280 wide, standard pixel format: what every phone decodes.
        args += ["-map", "0:v:0", "-map", "0:a:0?", "-c:v", "libx264", "-preset", "veryfast", "-crf", "24",
                 "-pix_fmt", "yuv420p", "-vf", "scale='trunc(min(1280,iw)/2)*2':-2"]
    else:
        args += ["-map", "0:a:0", "-vn"]
    args += ["-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(dst)]
    subprocess.run(args, check=True, capture_output=True, timeout=900)


def make(work: Path, media: dict, report_dir: Path, audit) -> dict | None:
    """Write report_dir/playback/ from the working copy and record it. Returns find()'s record."""
    if not (media.get("has_video") or media.get("has_audio")):
        return None
    ext = work.suffix.lower()
    video = bool(media.get("has_video"))
    if video:
        as_is = (ext, media.get("video_codec")) in VIDEO_AS_IS and media.get("audio_codec") in VIDEO_AUDIO_OK
        name = "playback" + (ext if as_is else ".mp4")
    else:
        as_is = (ext, media.get("audio_codec")) in AUDIO_AS_IS
        name = "playback" + (ext if as_is else ".m4a")
    out = report_dir / DIR
    tmp = report_dir / (DIR + ".tmp")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    try:
        if as_is:
            shutil.copyfile(work, tmp / name)
        else:
            _convert(work, tmp / name, video)
        info = {"file": name, "kind": "video" if video else "audio", "mime": MIME[Path(name).suffix],
                "converted": not as_is, "sha256": sha256_of(tmp / name), "size_bytes": (tmp / name).stat().st_size,
                "source_sha256": sha256_of(work)}
        (tmp / "playback.json").write_text(json.dumps(info, indent=2))
        shutil.rmtree(out, ignore_errors=True)
        tmp.rename(out)
    except Exception as exc:
        shutil.rmtree(tmp, ignore_errors=True)
        audit.record("playback_copy_failed", reason=f"{type(exc).__name__}: {str(exc)[:300]}")
        return None
    audit.record("playback_copy_created", file=f"{DIR}/{name}", sha256=info["sha256"], converted=info["converted"],
                 source_sha256=info["source_sha256"], note="for viewing in a browser; not used by the analysis")
    return find(report_dir)
