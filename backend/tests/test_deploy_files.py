"""The demo deploy copies a fixed list of files. Every results file the reports read must be on it,
or the demo quietly shows older figures (as happened with the voice v2.1 validation file)."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_every_results_file_the_reports_read_is_deployed():
    report_src = (ROOT / "backend" / "report.py").read_text()
    deploy_src = (ROOT / "deploy" / "deploy_demo.py").read_text()
    start = report_src.index("def _validation_summary")
    body = report_src[start:report_src.index("\ndef ", start + 1)]
    read = set(re.findall(r'"(\w+\.json)"', body))
    assert {"validation_summary.json", "post_freeze_results.json", "audio_v21_validation.json"} <= read
    for name in read:
        assert f"docs/benchmarks/{name}" in deploy_src, f"{name} is read by the reports but not deployed"
