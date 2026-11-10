"""Scores come from the file hash so tests are repeatable. They say nothing
about whether a file is fake.
"""

from __future__ import annotations

from pathlib import Path

from deeptrace.detectors.base import DetectionResult, Detector, Modality, SegmentFinding
from deeptrace.hashing import sha256_file


class DummyDetector(Detector):
    name = "dummy"
    version = "0.1.0"

    def __init__(self, modality: Modality = Modality.VIDEO, n_segments: int = 3):
        self.modality = modality
        self.n_segments = n_segments

    def detect(self, media_path: Path) -> DetectionResult:
        digest = sha256_file(media_path)
        seg_scores = [
            int(digest[i * 8 : i * 8 + 8], 16) / 0xFFFFFFFF for i in range(self.n_segments)
        ]
        segments = [
            SegmentFinding(
                start_s=float(i),
                end_s=float(i + 1),
                score=s,
                modality=self.modality,
                label="dummy",
                explanation="Placeholder score derived from the file hash.",
            )
            for i, s in enumerate(seg_scores)
        ]
        return DetectionResult(
            score=max(seg_scores) if seg_scores else 0.5,
            detector_name=self.name,
            detector_version=self.version,
            modality=self.modality,
            segments=segments,
            calibrated=False,
        )
