from __future__ import annotations

from abc import ABC, abstractmethod
from enum import Enum
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Modality(str, Enum):
    AUDIO = "audio"
    VIDEO = "video"
    AUDIOVISUAL = "audiovisual"


class SegmentFinding(BaseModel):
    model_config = ConfigDict(frozen=True)

    start_s: float = Field(ge=0, description="Segment start, seconds from media start")
    end_s: float = Field(ge=0, description="Segment end, seconds from media start")
    score: float = Field(ge=0, le=1, description="Probability this segment is synthetic")
    modality: Modality
    label: str = Field(description="Short machine label, e.g. 'face_blend_boundary'")
    explanation: str = Field(default="", description="Plain-language note for the report")

    @model_validator(mode="after")
    def _end_after_start(self) -> "SegmentFinding":
        if self.end_s < self.start_s:
            raise ValueError("end_s must be >= start_s")
        return self


class DetectionResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    score: float = Field(
        ge=0, le=1, description="Calibrated probability the whole file is synthetic"
    )
    detector_name: str
    detector_version: str
    modality: Modality
    segments: list[SegmentFinding] = Field(default_factory=list)
    calibrated: bool = Field(
        default=False,
        description="True only if score passed through a fitted calibrator",
    )


class Detector(ABC):
    """Change ``version`` whenever weights, preprocessing or calibration change,
    so every result can be traced to the exact model that produced it.
    """

    name: str
    version: str
    modality: Modality

    @abstractmethod
    def detect(self, media_path: Path) -> DetectionResult:
        ...

    @property
    def identifier(self) -> str:
        return f"{self.name}@{self.version}"
