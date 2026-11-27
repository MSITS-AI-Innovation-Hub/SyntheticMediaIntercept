"""The service scores as many frames per video as each model was validated on, so the
error rates quoted in the report apply to what the service does."""
import re
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))


def benchmark_frames(script: str) -> int:
    src = (REPO / "scripts" / script).read_text()
    return int(re.search(r"\.crops\(media_path, (\d+)\)", src).group(1))


@pytest.mark.parametrize("module, script", [("video_clip", "run_clip_benchmark.py"),
                                            ("video_trained", "run_effnet_benchmark.py")])
def test_service_scores_the_validated_number_of_frames(module, script):
    src = (REPO / "backend" / f"{module}.py").read_text()
    service = int(re.search(r"^N_FRAMES = (\d+)", src, re.M).group(1))
    assert service == benchmark_frames(script) == 8
