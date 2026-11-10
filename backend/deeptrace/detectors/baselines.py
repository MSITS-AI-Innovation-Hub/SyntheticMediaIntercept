"""The PoC heuristic baselines in backend/video.py and backend/audio.py,
wrapped as Detectors so the benchmark harness can measure them.

File-level scores go through backend/scoring.py, so a benchmark measures the
same number the pipeline puts in a report.
"""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

from deeptrace.detectors.base import DetectionResult, Detector, Modality, SegmentFinding

# The baselines live in the top-level `backend` package, which is imported
# from the repo root rather than installed. Works from a source checkout only.
_REPO_ROOT = Path(__file__).resolve().parents[3]
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

from backend import audio as audio_mod  # noqa: E402
from backend import ingest as ingest_mod  # noqa: E402
from backend import scoring as scoring_mod  # noqa: E402
from backend import video as video_mod  # noqa: E402

_NO_SEGMENTS = {"segments": []}


class _NoAudit:
    # Benchmark items are not case media, so nothing goes to an audit log.
    def record(self, event: str, **fields) -> dict:
        return {}


def _segments(result: dict, modality: Modality) -> list[SegmentFinding]:
    out = []
    for seg in result["segments"]:
        start, end = seg["segment_seconds"]
        features = ", ".join(f"{k}={v}" for k, v in seg.get("features", {}).items())
        out.append(
            SegmentFinding(
                start_s=start,
                end_s=end,
                score=seg["anomaly_score"],
                modality=modality,
                label=",".join(seg["anomaly_types"]) or "none",
                explanation=f"Heuristic baseline features: {features}" if features else "",
            )
        )
    return out


class _Baseline(Detector):
    use_video: bool
    use_audio: bool

    def __init__(self):
        # backend/ingest.probe returns {} when ffprobe is missing, which would
        # otherwise show up as "no usable stream" on every file.
        missing = [t for t in ("ffmpeg", "ffprobe") if shutil.which(t) is None]
        if missing:
            raise RuntimeError(f"{self.name} needs {' and '.join(missing)} on PATH")

    def detect(self, media_path: Path) -> DetectionResult:
        media_path = Path(media_path)
        # Same stream gating as backend/pipeline.py.
        media = ingest_mod.probe(media_path)
        video, audio = _NO_SEGMENTS, _NO_SEGMENTS
        if self.use_video and media.get("has_video"):
            video = video_mod.analyze_video(media_path, _NoAudit())
        if self.use_audio and media.get("has_audio"):
            audio = audio_mod.analyze_audio(media_path, _NoAudit())
        confidence = scoring_mod.score(video, audio)
        if confidence["overall_score"] is None:
            raise ValueError(
                f"{self.identifier} produced no score for {media_path.name}: "
                f"no usable {self.modality.value} stream"
            )
        return DetectionResult(
            score=confidence["overall_score"],
            detector_name=self.name,
            detector_version=self.version,
            modality=self.modality,
            segments=_segments(video, Modality.VIDEO) + _segments(audio, Modality.AUDIO),
            calibrated=False,
        )


_V = ingest_mod.MODEL_VERSIONS


class VideoBaselineDetector(_Baseline):
    name = "video-baseline"
    version = f"{_V['video_baseline']}+{_V['scoring']}"
    modality = Modality.VIDEO
    use_video, use_audio = True, False


class AudioBaselineDetector(_Baseline):
    name = "audio-baseline"
    version = f"{_V['audio_baseline']}+{_V['scoring']}"
    modality = Modality.AUDIO
    use_video, use_audio = False, True


class PipelineBaselineDetector(_Baseline):
    name = "pipeline-baseline"
    version = f"{_V['video_baseline']}+{_V['audio_baseline']}+{_V['scoring']}"
    modality = Modality.AUDIOVISUAL
    use_video, use_audio = True, True
