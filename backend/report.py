"""Unified two-tier report generation (Week 4, revised PoC v2.0).

Tier 1 is a plain-language summary for non-technical investigators.
Tier 2 is the granular technical detail for analysts who may testify.
Both tiers come from one JSON report, so the two views cannot drift
apart. The report is neutral and disclosable: it lists what was found,
where, how it fed the score, its limitations, and the full audit trail
reference. It does not declare a file "fake" or "authentic".
"""
from __future__ import annotations

import json
from pathlib import Path


def build_report(record: dict, video: dict, audio: dict,
                 confidence: dict, consistency: dict) -> dict:
    findings = []
    for module, result in (("video", video), ("audio", audio)):
        for seg in result["segments"]:
            if seg["anomaly_types"]:
                findings.append({"module": module,
                                 "segment_seconds": seg["segment_seconds"],
                                 "anomaly_score": seg["anomaly_score"],
                                 "anomaly_types": seg["anomaly_types"]})
    return {
        "report_version": "2.0",
        "file": {"filename": record["source_filename"],
                 "sha256": record["sha256"],
                 "size_bytes": record["size_bytes"],
                 "media": record["media"]},
        "model_versions": record["model_versions"],
        "confidence": confidence,
        "findings": findings,
        "findings_count": len(findings),
        "video_segments": len(video["segments"]),
        "audio_segments": len(audio["segments"]),
        "consistency_check": consistency,
        "limitations": [
            "PoC baseline detectors, not trained deepfake models.",
            "Confidence score is uncalibrated; Week 5 benchmarking is required before any evidentiary use.",
            "No DPS sample media was used; results here are on test media only.",
            "Consistency checking is a stub; the Phase 2 engine is not built.",
        ],
        "disclosure_note": ("This report is a single artefact for both "
                            "prosecution and defence review. It states "
                            "observations and scores, not a verdict."),
    }


def to_markdown(report: dict) -> str:
    conf = report["confidence"]
    score = conf["overall_score"]
    lines = [
        "# DeepTrace report (PoC v2.0)",
        "",
        "## Tier 1: plain-language summary",
        "",
        f"File: {report['file']['filename']}",
        f"SHA-256: `{report['file']['sha256']}`",
        "",
        ("No analysis modules produced a score for this file."
         if score is None else
         f"PoC anomaly score: **{score:.2f}** on a 0-1 scale "
         f"(higher means more anomaly signal). This is an uncalibrated "
         f"PoC score, not a probability that the file is synthetic."),
        "",
        f"Segments with flagged anomalies: {report['findings_count']} "
        f"({report['video_segments']} video, {report['audio_segments']} audio).",
        "",
        "## Tier 2: technical detail",
        "",
        f"Breakdown: {conf['breakdown']}",
        f"Calibration: {conf['calibration_status']}",
        "",
        "### Findings",
        "",
    ]
    if not report["findings"]:
        lines.append("No segment crossed a flag threshold.")
    for f in report["findings"]:
        lines.append(f"- {f['module']} {f['segment_seconds']}s, score "
                     f"{f['anomaly_score']}: {', '.join(f['anomaly_types'])}")
    lines += ["", "### Consistency check (stub)",
              f"Status: {report['consistency_check']['status']}",
              "", "### Limitations", ""]
    lines += [f"- {item}" for item in report["limitations"]]
    lines += ["", report["disclosure_note"], ""]
    return "\n".join(lines)


def write_report(report: dict, out_dir: Path) -> dict:
    (out_dir / "report.json").write_text(json.dumps(report, indent=2))
    (out_dir / "report.md").write_text(to_markdown(report))
    return {"report_json": str(out_dir / "report.json"),
            "report_markdown": str(out_dir / "report.md"),
            "audit_log": str(out_dir / "audit.jsonl")}
