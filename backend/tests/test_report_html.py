"""HTML report view (backend/report_html.py).

Reports are built with the real report, scoring and consistency modules
from stand-in module results, so no ffmpeg or model weights are needed.
"""
import json
import sys
from pathlib import Path

import pytest

# backend is imported from the repo root, like the baselines.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend import consistency, report, report_html, scoring  # noqa: E402

SHA = "ab" * 32


def clip_video(score):
    return {"module": "video_clip", "video_score": score,
            "segments": [{"segment_seconds": [1.0, 1.04], "anomaly_score": score,
                          "anomaly_types": ["model_flags_face_as_synthetic"] if score >= 0.5 else []}],
            "model": {"name": "clip-ml-head", "val_threshold": 0.2968,
                      "calibration": "platt_scaled_val_only"}}


def heuristic(module, score):
    return {"module": module, "segments": [{"segment_seconds": [0, 1], "anomaly_score": score,
                                            "anomaly_types": ["noise_like_spectrum"]}]}


NONE = {"module": "audio_baseline", "segments": [], "note": "no audio stream"}


def build(video, audio, context=None, has_video=True, has_audio=False):
    media = {"has_video": has_video, "has_audio": has_audio, "duration_seconds": 4.0}
    record = {"source_filename": "clip.mp4", "size_bytes": 1234, "sha256": SHA, "media": media,
              "officer_context": context or {}, "model_versions": {},
              "working_copy_sha256": SHA, "working_copy_matches_original": True}
    return report.build_report(record, video, audio, scoring.score(video, audio),
                               consistency.check(context or {}, media))


def test_flagged_file_shows_band_score_and_custody():
    page = report_html.render_page(build(clip_video(0.7), NONE), rid="0123456789ab")
    assert ">Flagged<" in page
    assert "<b>0.700</b>" in page  # same precision as the Tier 2 breakdown
    assert page.count(SHA) >= 2  # original and working copy
    assert "/report/0123456789ab/audit" in page
    assert "averages a trained model" not in page


def test_free_text_fields_are_escaped():
    evil = "<script>alert(1)</script>"
    page = report_html.render_page(build(clip_video(0.2), NONE,
                                         {"case_id": evil, "notes": evil, "submitter": evil}))
    assert "<script>" not in page
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in page


def test_heuristic_audio_is_shown_but_kept_out_of_the_result():
    page = report_html.render_page(build(clip_video(0.1), heuristic("audio_baseline", 0.55),
                                         has_audio=True))
    assert "The audio was only checked by a heuristic" in page
    assert "did not affect the result" in page
    assert ">Not flagged<" in page
    assert "Heuristic baseline, uncalibrated and not validated" in page
    assert "Result based on: video (trained face model)." in page


def test_reports_from_before_the_scoring_change_keep_their_warning():
    r = build(clip_video(0.1), heuristic("audio_baseline", 0.55), has_audio=True)
    for key in ("excluded_from_headline", "headline_modules", "module_kind"):
        del r["confidence"][key]
    assert "averages a trained model with a heuristic audio score" in report_html.render_page(r)


def test_trained_audio_basis_and_coverage_are_shown():
    a = {"module": "audio_w2v2", "audio_score": 0.97,
         "segments": [{"segment_seconds": [0, 4], "anomaly_score": 0.97,
                       "anomaly_types": ["model_flags_voice_as_synthetic"]}],
         "model": {"name": "w2v2-asvspoof-head", "val_threshold": None,
                   "calibration": "logistic_head_asvspoof_train"},
         "coverage": {"duration_seconds": 312.0, "windows_scored": 16, "windows_skipped_silent": 2,
                      "seconds_scored": 64}}
    page = report_html.render_page(build(clip_video(0.1), a, has_audio=True))
    assert ">Flagged<" in page
    assert "Result based on: audio (trained voice model), video (trained face model)." in page
    assert "16 windows of 4 s scored (64 s of 312.0 s, spread across the file); 2 silent windows skipped" in page
    assert "logistic head fitted on ASVspoof 2019 training data" in page
    assert "did not affect the result" not in page


def test_video_fallback_to_heuristic_is_called_out():
    page = report_html.render_page(build(heuristic("video_baseline", 0.6), NONE))
    assert "could not score this file" in page


def test_unscored_file_still_renders():
    empty = {"module": "video", "segments": [], "note": "no video stream"}
    page = report_html.render_page(build(empty, NONE, has_video=False))
    assert ">No score<" in page
    assert "No module produced a score." in page


def test_missing_examiner_fields_are_listed():
    page = report_html.render_page(build(clip_video(0.2), NONE, {"case_id": "DT-42"}))
    assert "Not provided: examiner to complete" in page
    assert "5.2_request.requestor" in page
    assert "5.1_general.case_identifier" not in page
    assert "DT-42" in page


def test_validation_table_marks_targets(monkeypatch):
    summary = {"model": "m", "status": "s", "targets": {"accuracy": ">= 0.85",
                                                        "false_positive_rate": "< 0.10"},
               "in_distribution_test_sets_fixed_0_5": {
                   "A": {"accuracy": 0.93, "accuracy_ci95": [0.87, 0.97], "fpr": 0.04}},
               "unseen_source_leave_one_out_fixed_0_5": {
                   "B": {"auc": 0.78, "accuracy": 0.653, "fpr": 0.123}},
               "conclusion": "Not shown on independent footage."}
    monkeypatch.setattr(report, "_validation_summary", lambda: summary)
    page = report_html.render_page(build(clip_video(0.2), NONE))
    assert "93.0% (87.0% to 97.0%) <span class='pass'>meets</span>" in page
    assert "65.3% <span class='miss'>misses</span>" in page
    assert page.count("<th>AUC</th>") == 1  # only set B reports AUC
    assert "Not shown on independent footage." in page
    assert "Audio model test sets" not in page


def test_independent_result_leads_and_is_explained_in_tier1():
    page = report_html.render_page(build(clip_video(0.7), NONE))
    tables = page.index("Known error rates")
    assert page.index("Independent test set", tables) < page.index("Test sets from sources", tables)
    assert "Celeb-DF v2 official test" in page
    assert "70.2% (63.1% to 76.5%) <span class='miss'>misses</span>" in page
    # The summary says it in one line, from the same figures.
    assert "70% on a dataset it never saw" in page and "wrongly flags 2-9% of real videos" in page


def test_independent_video_note_only_when_video_set_the_result():
    audio_only = {"module": "audio_w2v2", "audio_score": 0.9,
                  "segments": [{"segment_seconds": [0, 4], "anomaly_score": 0.9, "anomaly_types": []}],
                  "model": {"val_threshold": None, "calibration": "logistic_head_asvspoof_train"}}
    empty = {"module": "video", "segments": [], "note": "no video stream"}
    page = report_html.render_page(build(empty, audio_only, has_video=False, has_audio=True))
    assert "the video model wrongly flagged" not in page


def test_error_rates_shown_are_those_of_the_model_that_scored_the_file():
    voice = {"module": "audio_w2v2", "audio_score": 0.9,
             "segments": [{"segment_seconds": [0, 4], "anomaly_score": 0.9, "anomaly_types": []}],
             "model": {"val_threshold": None, "calibration": "logistic_head_asvspoof_train"}}
    empty = {"module": "video", "segments": [], "note": "no video stream"}
    page = report_html.render_page(build(empty, voice, has_video=False, has_audio=True))
    assert "Audio model test sets" in page and "ASVspoof 2021 LA" in page
    assert "of GSM mobile-phone audio" in page  # the one-line summary
    rates = page[page.index("id='error-rates'"):page.index("id='custody'")]
    assert "Celeb-DF" not in rates and "Face model," not in rates
    face = report_html.render_page(build(clip_video(0.2), NONE))
    assert "Audio model test sets" not in face and "Voice model," not in face
    assert "ASVspoof 2019 LA eval, as MP3" not in face  # the replaced voice model is never shown


def test_write_report_saves_html(tmp_path):
    files = report.write_report(build(clip_video(0.7), NONE), tmp_path)
    page = Path(files["report_html"]).read_text(encoding="utf-8")
    assert page.startswith("<!doctype html>")
    assert json.loads(Path(files["report_json"]).read_text())["confidence"]["overall_score"] == 0.7


def test_web_report_route_serves_html(monkeypatch, tmp_path):
    pytest.importorskip("fastapi")
    pytest.importorskip("httpx")
    from fastapi.testclient import TestClient

    from backend import web

    rid = "0123456789ab"
    (tmp_path / rid).mkdir()
    (tmp_path / rid / "report.json").write_text(json.dumps(build(clip_video(0.7), NONE)))
    monkeypatch.setattr(web, "REPORTS", tmp_path)
    monkeypatch.setattr(web, "ORIGIN_SECRET", "")
    monkeypatch.setattr(web, "_user_from", lambda request: "tester")
    r = TestClient(web.app).get(f"/report/{rid}")
    assert r.status_code == 200
    assert "Tier 1: summary for investigators" in r.text
    assert "script-src" not in r.headers["content-security-policy"]
    assert r.headers["x-frame-options"] == "DENY"


def test_unreliable_audio_is_explained_and_cannot_flag():
    a = {"module": "audio_w2v2", "audio_score": 0.95,
         "segments": [{"segment_seconds": [0, 4], "anomaly_score": 0.95, "anomaly_types": []}],
         "model": {"val_threshold": None, "calibration": "logistic_head_asvspoof_train",
                   "unreliable": "MP3 audio: flags most real speech"}}
    empty = {"module": "video", "segments": [], "note": "no video stream"}
    page = report_html.render_page(build(empty, a, has_video=False, has_audio=True))
    assert ">Inconclusive<" in page
    assert "not reliable for it (MP3 audio: flags most real speech)" in page
    assert "cannot be flagged" in page


def test_timeline_marks_each_segment_by_band():
    v = clip_video(0.7)
    v["segments"] = [{"segment_seconds": [t, t + 0.04], "anomaly_score": s, "anomaly_types": []}
                     for t, s in ((0.0, 0.1), (2.0, 0.4), (4.0, 0.9))]
    r = build(v, NONE)
    assert r["segments"]["video"] == [[0.0, 0.04, 0.1], [2.0, 2.04, 0.4], [4.0, 4.04, 0.9]]
    page = report_html.render_page(r)
    assert "Where in the file" in page and "<svg class='timeline'" in page
    assert page.count("class='tl-ok' ") == 1 and page.count("class='tl-warn' ") == 1
    assert page.count("class='tl-flag' ") == 1 and "video 4.0-4.0 s: score 0.900" in page
    # Each mark carries its lane and time, so the page script can light up the matching frame.
    assert "data-lane='video' data-t='4.00'" in page


def test_reports_without_segments_have_no_timeline():
    r = build(clip_video(0.7), NONE)
    del r["segments"]
    assert "Where in the file" not in report_html.render_page(r)



def test_section_bar_folds_and_notes():
    page = report_html.render_page(build(clip_video(0.7), NONE), rid="0123456789ab")
    nav = page[page.index("class='jump"):page.index("</nav>")]
    assert "href='#summary'" in nav and "href='#technical'" in nav and "href='#custody'" in nav
    assert "href='#frames'" not in nav  # this report has no frame images
    # Folded only by the page script: the document itself has them open, for saved and printed copies.
    assert "<details class='fold' id='error-rates' open data-stay-open>" in page
    assert "<details class='fold' id='examination' open>" in page  # written open; the page script folds it
    assert '<div class="callout info">Note from the analysis: no audio stream</div>' in page
    assert '<div class="callout">Note from the analysis' not in page


def test_printed_cover_has_the_result_hash_and_link(monkeypatch):
    r = build(clip_video(0.7), NONE)
    page = report_html.render_page(r, rid="0123456789ab", link="https://demo.example/report/0123456789ab")
    cover = page[page.index("<section class='cover print-only'>"):page.index("</section>", page.index("class='cover"))]
    assert ">Flagged<" in cover and "score 0.700 of 1.000" in cover and SHA in cover
    assert "https://demo.example/report/0123456789ab" in cover and "0123456789ab" in cover
    # Without the optional QR package the link is still printed, as text.
    monkeypatch.setitem(sys.modules, "segno", None)
    page = report_html.render_page(r, rid="0123456789ab", link="https://demo.example/report/0123456789ab")
    assert "<svg" not in page[page.index("cover-qr"):page.index("</div>", page.index("cover-qr"))]
    assert "https://demo.example/report/0123456789ab" in page
    # No public address: no link section at all.
    assert "class='cover-qr'" not in report_html.render_page(r, rid="0123456789ab")
