"""Post-freeze results: run records -> post_freeze_results.json -> the report."""
import json
import sys
from pathlib import Path

# backend and scripts are imported from the repo root, like the baselines.
REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO)); sys.path.insert(0, str(REPO / "scripts"))

from deeptrace.benchmark.runner import run_benchmark  # noqa: E402
from deeptrace.detectors import DummyDetector  # noqa: E402

import summarize_postfreeze as sp  # noqa: E402
from backend import report, report_html  # noqa: E402


def records(tmp_path):
    data = tmp_path / "data"
    data.mkdir()
    rows = ["path,label"]
    for i in range(30):
        (data / f"c{i}.bin").write_bytes(f"clip {i}".encode())
        rows.append(f"c{i}.bin,{i % 2}")
    (data / "manifest.csv").write_text("\n".join(rows) + "\n")
    runs = tmp_path / "runs"
    runs.mkdir()
    out = {}
    for name in ("RTFS-10k-test__original", "RTFS-10k-test__480p_crf30", "InTheWild", "Unrelated-set"):
        rec = run_benchmark(DummyDetector(), data / "manifest.csv", n_boot=50, dataset_name=name)
        (runs / f"{name}.json").write_text(json.dumps(rec))
        out[name] = rec
    return runs, out


def test_records_become_traceable_table_rows(tmp_path):
    runs, recs = records(tmp_path)
    s = sp.summarize([runs])
    rtfs = s["video_robustness_fixed_0_5"]["RTFS-10k test (the frozen test set, 100 real + 100 fake)"]
    assert list(rtfs) == ["480p, H.264 CRF 30", "Original"]  # sorted by record file name
    m = recs["RTFS-10k-test__original"]["metrics"]
    assert rtfs["Original"]["accuracy"] == round(m["accuracy"]["estimate"], 4)
    assert rtfs["Original"]["fpr_ci95"] == [round(m["fpr"]["lower"], 4), round(m["fpr"]["upper"], 4)]
    assert s["audio_test_sets_fixed_0_5"]["In-the-Wild (real-world speech of public figures)"]["All clips"]["n"] == 30
    assert "Unrelated-set" not in s["sources"]
    assert s["sources"]["InTheWild"]["run_id"] == recs["InTheWild"]["run_id"]


def test_report_shows_post_freeze_section_and_frozen_file_is_untouched(tmp_path, monkeypatch):
    frozen = REPO / "docs" / "benchmarks" / "validation_summary.json"
    before = frozen.read_bytes()
    runs, _ = records(tmp_path)
    later = tmp_path / "post_freeze_results.json"
    later.write_text(json.dumps(sp.summarize([runs])))
    real_summary = report._validation_summary

    def with_later():
        s = real_summary()
        s["post_freeze"] = json.loads(later.read_text())
        return s

    monkeypatch.setattr(report, "_validation_summary", with_later)
    r = report.build_report({"source_filename": "x", "size_bytes": 1, "sha256": "0" * 64,
                             "media": {"has_video": True}, "officer_context": {}, "model_versions": {}},
                            {"segments": []}, {"segments": []},
                            {"overall_score": None, "decision_band": "no_score", "breakdown": {}},
                            {"checks": []})
    page = report_html.render_page(r)
    assert "Added after the freeze (2026-11-26)" in page
    assert "Video model under field conditions: RTFS-10k test" in page and "480p, H.264 CRF 30" in page
    assert "Audio model on further test sets: In-the-Wild" in page
    assert frozen.read_bytes() == before


def test_unscored_files_are_named_and_field_warning_shown():
    pf = {"status": "post_freeze_2026-11-26", "note": "n",
          "video_robustness_fixed_0_5": {"Set A": {"Low light": {"n": 124, "failed": 76, "accuracy": 0.48,
                                                                "accuracy_ci95": [0.4, 0.57], "fpr": 0.0,
                                                                "fpr_ci95": [0.0, 0.06]}}}}
    html = report_html._post_freeze(pf)
    assert "Low light (no score for 76 of 200 files)" in html
    r = {"confidence": {"headline_modules": ["video"]}, "validation_summary": {"post_freeze": pf}}
    assert "Heavy compression, motion blur and low light" in report_html._field_conditions_note(r)
    r["confidence"]["headline_modules"] = ["audio"]
    assert report_html._field_conditions_note(r) == ""


def test_audio_real_world_warning_only_when_voice_model_set_the_result():
    pf = {"audio_test_sets_fixed_0_5": {"In-the-Wild (real-world speech of public figures)": {
        "All clips": {"n": 31743, "accuracy": 0.72, "fpr": 0.442, "fpr_ci95": [0.435, 0.449]}}}}
    r = {"confidence": {"headline_modules": ["audio", "video"]}, "validation_summary": {"post_freeze": pf}}
    assert "wrongly flagged 44.2% of real speech" in report_html._audio_field_note(r)
    r["confidence"]["headline_modules"] = ["video"]
    assert report_html._audio_field_note(r) == ""
