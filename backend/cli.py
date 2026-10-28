"""Usage: python -m backend.cli <media-file> [--context '{"claimed_source": "..."}']

Prints the report JSON path and the overall PoC score. Reports land in
reports/<sha256[:12]>/ with report.json, report.md and audit.jsonl.
Run from the repository root so `backend` imports resolve.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from backend.pipeline import analyze  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="DeepTrace PoC analyser")
    parser.add_argument("media")
    parser.add_argument("--context", default="{}",
                        help="JSON officer-context fields")
    parser.add_argument("--reports", default="reports")
    args = parser.parse_args()
    result = analyze(args.media, json.loads(args.context), args.reports)
    print(f"report: {result['files']['report_json']}")
    print(f"score: {result['confidence']['overall_score']} "
          f"({result['confidence']['calibration_status']})")
    print(f"findings: {result['findings_count']} flagged segments")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
