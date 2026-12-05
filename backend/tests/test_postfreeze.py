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
    # No trained model scored this file, so no error rate applies to it and none is shown.
    assert "No trained model scored this file" in page and "Later tests" not in page
    html = report_html._post_freeze(r["validation_summary"]["post_freeze"])
    assert "Later tests, on harder files (2026-11-26)" in html
    assert "Video model under field conditions: RTFS-10k test" in html and "480p, H.264 CRF 30" in html
    assert "Audio model on further test sets: In-the-Wild" in html
    assert "In-the-Wild" not in report_html._post_freeze(r["validation_summary"]["post_freeze"], models=("video",))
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


def test_breakdowns_with_real_clips_are_shown_and_nan_is_not_written(tmp_path):
    m = {"n": 10, "n_authentic": 4, "n_synthetic": 6, "accuracy": {"estimate": 0.9, "lower": 0.6, "upper": 0.98},
         "fpr": {"estimate": float("nan"), "lower": float("nan"), "upper": float("nan")},
         "tpr": {"estimate": 1.0, "lower": 0.6, "upper": 1.0}}
    assert sp.row(m)["fpr"] is None and sp.row(m)["fpr_ci95"] == [None, None]
    real = {"n": 5, "n_real": 5, "n_fake": 0, "accuracy": 0.8, "accuracy_ci95": [0.4, 0.96], "fpr": 0.2,
            "fpr_ci95": [0.04, 0.6]}
    fake_only = {**real, "n_real": 0, "fpr": None, "fpr_ci95": [None, None]}
    pf = {"status": "post_freeze_2026-11-26", "audio_breakdowns_fixed_0_5": {"Set": {
        "source": {"vcc2018": real}, "codec": {"low_mp3": real, "x": fake_only}, "vocoder": {"v": real}}}}
    html = report_html._post_freeze(pf)
    assert "Audio model by where the speech came from: Set" in html
    assert "Voice Conversion Challenge 2018 speech (5 real)" in html
    assert "by codec" not in html  # one group has no real clips
    assert "by vocoder" not in html  # not a breakdown the report shows


def test_job_commit_fills_records_written_without_git(tmp_path):
    runs, recs = records(tmp_path)
    (runs / "jobs.json").write_text(json.dumps({"jobs": [{"job": "j1", "git_commit": "abc123",
                                                           "records": ["InTheWild.json"]}]}))
    for name in ("InTheWild.json",):
        rec = json.loads((runs / name).read_text()); rec["environment"]["git_commit"] = None
        (runs / name).write_text(json.dumps(rec))
    s = sp.summarize([runs])
    assert s["sources"]["InTheWild"]["git_commit"] == "abc123" and s["sources"]["InTheWild"]["job"] == "j1"
    assert "jobs" not in s["sources"]


def test_reports_describe_the_voice_model_in_use_with_v1_as_history():
    s = report._validation_summary()
    assert s["audio_status"].startswith("validated_2026-11-29")
    assert any(k.startswith("ASVspoof 2021 LA") for k in s["audio_test_sets_fixed_0_5"])
    assert any(k.startswith("ASVspoof 2019 LA eval") for k in s["previous_audio_model"]["audio_test_sets_fixed_0_5"])
    r = {"confidence": {"headline_modules": ["audio"]}, "validation_summary": s}
    note = report_html._audio_field_note(r)
    assert "phone and VoIP networks" in note and "GSM" in note and "In-the-Wild" not in note
    voice = {"validation_summary": s, "modules_used": [None, "audio_w2v2"], "confidence": {"breakdown": {"audio": 0.9}}}
    html = report_html._validation(voice)
    # The voice model in use, with its phone-codec rows; v1's results stay in the JSON, not on the page.
    assert "GSM (mobile phone)" in html and "Voice model, phone and call audio by codec" in html
    assert "Previous voice model" not in html and "44.2%" not in html and "In-the-Wild (real-world" not in html
    face = {"validation_summary": s, "modules_used": ["video_clip", None], "confidence": {"breakdown": {"video": 0.9}}}
    assert "Audio model" not in report_html._validation(face) and "GSM" not in report_html._validation(face)
