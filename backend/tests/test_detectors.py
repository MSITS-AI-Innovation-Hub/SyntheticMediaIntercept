import pytest
from pydantic import ValidationError

from deeptrace.detectors import DetectionResult, DummyDetector, Modality, SegmentFinding


def test_dummy_is_deterministic(tmp_path):
    f = tmp_path / "a.mp4"
    f.write_bytes(b"clip-a")
    d = DummyDetector()
    r1, r2 = d.detect(f), d.detect(f)
    assert r1 == r2
    assert 0 <= r1.score <= 1
    assert len(r1.segments) == 3
    assert r1.score == max(s.score for s in r1.segments)
    assert d.identifier == "dummy@0.1.0"


def test_dummy_differs_by_content(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    a.write_bytes(b"one")
    b.write_bytes(b"two")
    d = DummyDetector()
    assert d.detect(a).score != d.detect(b).score


def test_segment_validation():
    with pytest.raises(ValidationError):
        SegmentFinding(start_s=2, end_s=1, score=0.5, modality=Modality.AUDIO, label="x")
    with pytest.raises(ValidationError):
        SegmentFinding(start_s=0, end_s=1, score=1.5, modality=Modality.AUDIO, label="x")


def test_result_roundtrips_json():
    r = DetectionResult(
        score=0.8,
        detector_name="t",
        detector_version="1",
        modality=Modality.VIDEO,
        segments=[SegmentFinding(start_s=0, end_s=1, score=0.8, modality="video", label="x")],
    )
    assert DetectionResult.model_validate_json(r.model_dump_json()) == r
