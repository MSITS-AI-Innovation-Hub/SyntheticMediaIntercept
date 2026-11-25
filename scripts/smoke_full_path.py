"""Smoke test of the full upload-to-report path on one real clip.
Usage: python scripts/smoke_full_path.py <media> [reports_dir]"""
import json, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.pipeline import analyze

media = sys.argv[1]
root = sys.argv[2] if len(sys.argv) > 2 else tempfile.mkdtemp()
r = analyze(media, {"case_id": "TEST-001", "requestor_name": "smoke test"}, root)
c = r["confidence"]
print("modules:", r["modules_used"])
print("score:", c["overall_score"], c["decision_band"], c["calibration_status"])
print("missing required fields:", len(r["incomplete_required_fields"]))
print("report sha256:", r["files"]["report_json_sha256"][:16])
print(Path(r["files"]["audit_log"]).read_text().splitlines()[-1][:300])
