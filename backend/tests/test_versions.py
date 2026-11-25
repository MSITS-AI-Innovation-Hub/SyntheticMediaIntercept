"""Version labels written into every report must match the code and the registry.

They had drifted: reports said report-2.0 and scoring-0.1 after the report
format moved to 3.0 and the scoring rule changed.
"""
import json
import sys
from pathlib import Path

# backend is imported from the repo root, like the baselines.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend import consistency, ingest, report, scoring  # noqa: E402

REGISTRY = json.loads((Path(__file__).resolve().parents[2] / "models" / "registry.json").read_text())


def test_report_label_matches_report_format():
    media = {"has_video": False, "has_audio": False}
    record = {"source_filename": "x", "size_bytes": 0, "sha256": "0" * 64, "media": media,
              "officer_context": {}, "model_versions": ingest.MODEL_VERSIONS}
    empty = {"segments": []}
    r = report.build_report(record, empty, empty, scoring.score(empty, empty), consistency.check({}, media))
    assert ingest.MODEL_VERSIONS["report"] == f"report-{r['report_version']}"


def test_labels_match_the_registry():
    for key in ("scoring", "video_baseline", "audio_baseline"):
        assert ingest.MODEL_VERSIONS[key] == REGISTRY[key]["version"], key
