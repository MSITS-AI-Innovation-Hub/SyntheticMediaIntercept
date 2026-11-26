"""HTML view of a DeepTrace report, for the web service and for printing.

Renders the same report.json as report.to_markdown, so the page, the
Markdown and the JSON cannot disagree. Tier 1 is for investigators,
Tier 2 for analysts who may testify. Every value from the report is
HTML-escaped: case fields are free text typed at upload. The page has
no scripts, so it works under the service's Content-Security-Policy;
it is printed with the browser's own print command.
"""
from __future__ import annotations

import html

from .report import BAND_TEXT, NP

BANDS = {
    "flagged_at_fixed_0.5": ("Flagged", "flag"),
    "inconclusive": ("Inconclusive", "warn"),
    "not_flagged": ("Not flagged", "ok"),
    "no_score": ("No score", "muted"),
}
CALIBRATION_TEXT = {
    "platt_scaled_val_only": "Trained model, calibrated on validation data only",
    "logistic_head_asvspoof_train": "Trained model, logistic head fitted on ASVspoof 2019 training data",
    "uncalibrated_poc_score": "Heuristic baseline, uncalibrated and not validated",
}
MODULE_TEXT = {
    "video_clip": "trained face model", "video_trained": "trained face model (CNN)",
    "video_baseline": "heuristic frame check", "audio_w2v2": "trained voice model",
    "audio_baseline": "heuristic spectrum check",
}
SECTION_TITLES = {
    "5.1_general": "5.1 General", "5.2_request": "5.2 Request", "5.3_items": "5.3 Items examined",
    "5.4_results_and_details": "5.4 Results and details",
    "5.5_opinions_and_conclusions": "5.5 Opinions and conclusions",
    "5.6_disposition": "5.6 Disposition", "5.7_authorization": "5.7 Authorization",
}
VALIDATION_SETS = (
    ("independent_test_sets_fixed_0_5", "Independent test set (never used for training, selection or calibration)"),
    ("in_distribution_test_sets_fixed_0_5", "Test sets from sources the model was trained on"),
    ("unseen_source_leave_one_out_fixed_0_5", "Sources the model never saw in training"),
)
AUDIO_SETS = "audio_test_sets_fixed_0_5"
MAX_FINDINGS = 50

CSS = """
:root{--bg:#f7f7f5;--card:#fff;--fg:#1c1c1a;--muted:#5f5f5a;--line:#deded8;--accent:#1f4e79;
--ok:#1e6b3a;--ok-bg:#e3f2e8;--warn:#8a5a00;--warn-bg:#fdf1d6;--flag:#a3261c;--flag-bg:#fbe3e0;
--np:#7a4b00;--np-bg:#fff3cd}
@media (prefers-color-scheme:dark){:root{--bg:#141413;--card:#1e1e1c;--fg:#ececea;--muted:#a8a8a2;
--line:#34342f;--accent:#8db8e3;--ok:#7fd19b;--ok-bg:#16301f;--warn:#f0c060;--warn-bg:#33280f;
--flag:#f2958c;--flag-bg:#3a1714;--np:#f0c060;--np-bg:#33280f}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:60rem;margin:0 auto;padding:1.5rem 1rem 3rem}
a{color:var(--accent)}
h1{font-size:1.5rem;margin:.2rem 0}
h2{font-size:1.15rem;margin:0 0 .8rem}
h3{font-size:1rem;margin:1.4rem 0 .5rem}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;padding:1.2rem 1.3rem;margin:1rem 0}
.meta,.small{color:var(--muted);font-size:.85rem}
.nav{display:flex;flex-wrap:wrap;gap:.4rem 1rem;font-size:.9rem;margin-bottom:.8rem}
.tier{font-size:.75rem;letter-spacing:.06em;text-transform:uppercase;color:var(--muted);margin-bottom:.2rem}
.pill{display:inline-block;padding:.1rem .55rem;border-radius:999px;font-size:.8rem;font-weight:600}
.pill.ok{color:var(--ok);background:var(--ok-bg)}.pill.warn{color:var(--warn);background:var(--warn-bg)}
.pill.flag{color:var(--flag);background:var(--flag-bg)}.pill.muted{color:var(--muted);background:var(--bg)}
.verdict{display:flex;flex-wrap:wrap;align-items:center;gap:.6rem 1.2rem}
.verdict .band{font-size:1.6rem;font-weight:700;padding:.25rem .9rem;border-radius:8px}
.band.ok{color:var(--ok);background:var(--ok-bg)}.band.warn{color:var(--warn);background:var(--warn-bg)}
.band.flag{color:var(--flag);background:var(--flag-bg)}.band.muted{color:var(--muted);background:var(--bg)}
.score{font-size:1.1rem}
.meter{position:relative;height:12px;border-radius:6px;margin:1.7rem 0 1.9rem;
background:linear-gradient(90deg,var(--ok-bg),var(--warn-bg),var(--flag-bg));border:1px solid var(--line)}
.meter .dot{position:absolute;top:50%;width:18px;height:18px;margin:-9px 0 0 -9px;border-radius:50%;
background:var(--fg);border:3px solid var(--card)}
.meter .tick{position:absolute;top:-6px;bottom:-6px;width:2px;background:var(--muted)}
.meter .tick span{position:absolute;top:-1.35rem;left:50%;transform:translateX(-50%);white-space:nowrap;
font-size:.72rem;color:var(--muted)}
.meter .tick.below span{top:auto;bottom:-1.35rem}
.callout{border-left:4px solid var(--warn);background:var(--warn-bg);padding:.6rem .9rem;border-radius:6px;margin:.8rem 0}
.callout.info{border-color:var(--accent);background:var(--bg)}
ul{margin:.3rem 0;padding-left:1.2rem}
table{width:100%;border-collapse:collapse;font-size:.9rem}
th,td{text-align:left;padding:.4rem .5rem;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--muted);font-weight:600}
.scroll{overflow-x:auto}
dl{display:grid;grid-template-columns:minmax(9rem,16rem) 1fr;gap:.3rem 1rem;margin:0}
dt{color:var(--muted)}dd{margin:0;overflow-wrap:anywhere}
code,.hash{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:.82rem;overflow-wrap:anywhere}
.np{color:var(--np);background:var(--np-bg);padding:0 .35rem;border-radius:4px;font-size:.82rem}
.pass{color:var(--ok);font-weight:600}.miss{color:var(--flag);font-weight:600}
.status{font-weight:700;color:var(--flag)}
footer{margin-top:2rem;font-size:.8rem;color:var(--muted)}
.timeline{width:100%;height:auto;display:block;margin:.4rem 0}
.tl-lane{fill:var(--bg);stroke:var(--line)}.tl-label{fill:var(--muted);font-size:13px}
.tl-ok{fill:var(--ok)}.tl-warn{fill:var(--warn)}.tl-flag{fill:var(--flag)}
.key{display:inline-block;width:.8rem;height:.8rem;border-radius:2px;vertical-align:middle;margin:0 .2rem 0 .6rem}
.key.tl-ok{background:var(--ok)}.key.tl-warn{background:var(--warn)}.key.tl-flag{background:var(--flag)}
@media (max-width:600px){dl{grid-template-columns:1fr}dt{margin-top:.4rem}}
@media print{:root{--bg:#fff;--card:#fff;--fg:#000;--muted:#444;--line:#bbb}
body{font-size:11pt}main{max-width:none;padding:0}.nav,.noprint{display:none}
.card{border:none;padding:0;margin:0 0 1rem;break-inside:avoid-page}
.tier2{break-before:page}h3{break-after:avoid}.keep,.scroll,tr{break-inside:avoid}a{color:inherit;text-decoration:none}}
"""


def _e(value) -> str:
    return html.escape("" if value is None else str(value))


def _val(value) -> str:
    """One report value as HTML; NOT_PROVIDED is highlighted for the examiner."""
    if value == NP:
        return '<span class="np">Not provided: examiner to complete</span>'
    if isinstance(value, dict):
        return "; ".join(f"{_e(k)}: {_val(v)}" for k, v in value.items()) or "none"
    if isinstance(value, list):
        if value and all(isinstance(v, dict) for v in value):
            return "".join(f"<div>{_val(v)}</div>" for v in value)
        return ", ".join(_val(v) for v in value) or "none"
    if isinstance(value, bool):
        return "yes" if value else "no"
    return _e(value)


def _num(x, digits: int = 2) -> str:
    return "n/a" if x is None else f"{x:.{digits}f}"


def _pct(x) -> str:
    return "n/a" if x is None else f"{100 * x:.1f}%"


def _count(n: int, noun: str) -> str:
    return f"{n} {noun}{'' if n == 1 else 's'}"


def _ci(pair) -> str:
    return f" ({_pct(pair[0])} to {_pct(pair[1])})" if pair else ""


def _meter(score: float, val_thr: float | None) -> str:
    # The flag line is labelled above the bar and the threshold below, so
    # the two labels cannot collide when the threshold is close to 0.5.
    marks = '<div class="tick" style="left:50%"><span>0.50 flag line</span></div>'
    if val_thr is not None:
        marks += (f'<div class="tick below" style="left:{100 * val_thr:.1f}%"><span>'
                  f'{val_thr:.2f} threshold</span></div>')
    return (f'<div class="meter" role="img" aria-label="Score {score:.3f} on a 0 to 1 scale">{marks}'
            f'<div class="dot" style="left:{100 * min(1.0, max(0.0, score)):.1f}%"></div></div>'
            '<p class="small">Scale: 0 means fewer indicators of synthetic media, 1 means more.</p>')


def _warnings(report: dict) -> list[str]:
    conf = report["confidence"]
    out = []
    used = [m for m in report.get("modules_used", []) if m]
    if "video_baseline" in used and report["file"]["media"].get("has_video"):
        excluded = "video" in conf.get("excluded_from_headline", [])
        out.append("The trained video model could not score this file (for example, no face was found), so "
                   "the video was only checked by a heuristic that has not been shown to detect manipulation. "
                   + ("Its score did not affect the result." if excluded else "Do not rely on it."))
    if "excluded_from_headline" in conf:
        notes = conf.get("module_note") or {}
        for name in conf["excluded_from_headline"]:
            if name in notes:
                out.append(f"The {name} model is not reliable for this file ({notes[name]}). "
                           "Its score is listed below but did not affect the result.")
            elif name != "video" or "video_baseline" not in used:
                out.append(f"The {name} was only checked by a heuristic that has not been validated. "
                           "Its score is listed below but did not affect the result.")
        if conf.get("calibration_status") == "trained_model_unreliable_for_input":
            for name in conf.get("headline_modules", []):
                if name in notes:
                    out.append(f"The only model that scored this file is not reliable for it ({notes[name]}). "
                               "The result therefore cannot be flagged; at most it is inconclusive.")
        if conf.get("overall_score") is not None and conf.get("calibration_status") == "uncalibrated_poc_score":
            out.append("No trained model could score this file. The result comes from heuristic checks "
                       "that have not been shown to detect manipulation. Do not rely on it.")
    else:
        # Reports written before scoring kept heuristics out of the headline.
        heuristic = [name for name, status in (conf.get("module_calibration") or {}).items()
                     if status.startswith("uncalibrated")]
        if heuristic and len(conf.get("breakdown", {})) > 1:
            out.append(f"The overall score averages a trained model with a heuristic "
                       f"{' and '.join(heuristic)} score. The heuristic part is not validated and can move "
                       f"the result in either direction; read the per-module scores below.")
    out += [f"Note from the analysis: {n}" for n in report.get("notes", [])]
    return out


def _basis(report: dict) -> str:
    """Which modules set the result, in words."""
    names = dict(zip(("video", "audio"), report.get("modules_used") or []))
    head = report["confidence"].get("headline_modules")
    if not head:
        return ""
    parts = [f"{n} ({MODULE_TEXT.get(names.get(n), names.get(n) or 'unknown model')})" for n in head]
    return f"<p class='small'>Result based on: {_e(', '.join(parts))}.</p>"


def _coverage(report: dict) -> str:
    c = (report.get("coverage") or {}).get("audio")
    if not c:
        return ""
    skipped = c.get("windows_skipped_silent", 0)
    return (f"<p class='small'>Audio coverage: {_count(c['windows_scored'], 'window')} of 4 s scored "
            f"({c['seconds_scored']} s of {c['duration_seconds']} s, spread across the file)"
            + (f"; {_count(skipped, 'silent window')} skipped" if skipped else "") + ".</p>")


def _independent_note(report: dict) -> str:
    """The video model's false-positive rate on independent footage, in plain words,
    when the video model helped set this result."""
    if "video" not in (report["confidence"].get("headline_modules") or []):
        return ""
    sets = (report.get("validation_summary") or {}).get("independent_test_sets_fixed_0_5") or {}
    for name, m in sets.items():
        if m.get("fpr") is not None:
            return (f"<li>On an independent test set ({_e(name.split(' (')[0])}) the video model wrongly "
                    f"flagged {_pct(m['fpr'])} of real videos. A flag on unfamiliar footage is weak evidence "
                    "on its own.</li>")
    return ""


def _timeline(report: dict) -> str:
    """Where in the file each module scored what: one lane per module, one mark per
    segment, coloured by score band. Older reports without segments get none."""
    segs = report.get("segments") or {}
    lanes = [(name, segs[name]) for name in ("video", "audio") if segs.get(name)]
    if not lanes:
        return ""
    end = max(max(s[1] for s in rows) for _, rows in lanes) or 1.0
    width, lane_h, left = 1000, 34, 70
    scale = (width - left - 10) / end
    parts = []
    for i, (name, rows) in enumerate(lanes):
        y = 8 + i * (lane_h + 10)
        parts.append(f"<text x='0' y='{y + lane_h / 2 + 5}' class='tl-label'>{_e(name)}</text>"
                     f"<rect x='{left}' y='{y}' width='{width - left - 10}' height='{lane_h}' class='tl-lane'/>")
        for start, stop, score in rows:
            cls = "tl-flag" if score >= 0.5 else "tl-warn" if score >= 0.3 else "tl-ok"
            x = left + start * scale
            w = max(3.0, (stop - start) * scale)
            parts.append(f"<rect x='{x:.1f}' y='{y + 4}' width='{w:.1f}' height='{lane_h - 8}' class='{cls}'>"
                         f"<title>{_e(name)} {start:.1f}-{stop:.1f} s: score {score:.3f}</title></rect>")
    h = 8 + len(lanes) * (lane_h + 10) + 18
    axis = f"<text x='{left}' y='{h - 2}' class='tl-label'>0 s</text>" \
           f"<text x='{width - 10}' y='{h - 2}' class='tl-label' text-anchor='end'>{end:.1f} s</text>"
    return ("<h3>Where in the file</h3><svg class='timeline' viewBox='0 0 {w} {h}' role='img' "
            "aria-label='Score of each scored segment over time'>{body}</svg>"
            "<p class='small'><span class='key tl-ok'></span> below 0.3 <span class='key tl-warn'></span> 0.3 to 0.5 "
            "<span class='key tl-flag'></span> 0.5 or above. Hover a mark for its time and score.</p>"
            ).format(w=width, h=h, body="".join(parts) + axis)


def _tier1(report: dict) -> str:
    conf, f = report["confidence"], report["file"]
    label, cls = BANDS.get(conf.get("decision_band"), BANDS["no_score"])
    score = conf.get("overall_score")
    media = f.get("media") or {}
    kinds = [k for k, flag in (("video", media.get("has_video")), ("audio", media.get("has_audio"))) if flag]
    parts = [
        '<section class="card"><div class="tier">Tier 1: summary for investigators</div>',
        '<h2>What the analysis found</h2>',
        f'<div class="verdict"><span class="band {cls}">{_e(label)}</span>',
        f'<span class="score">Score <b>{_num(score, 3)}</b> of 1.000</span></div>' if score is not None
        else "</div>",
        f"<p>{_e(BAND_TEXT.get(conf.get('decision_band'), ''))}</p>",
        _basis(report),
    ]
    if score is not None:
        parts.append(_meter(score, conf.get("val_threshold_used_for_band")))
    parts += [f'<div class="callout">{_e(w)}</div>' for w in _warnings(report)]
    parts += [
        "<h3>What this means</h3><ul>",
        "<li>The score is not a probability that the file is fake, and the result is not a verdict.</li>",
        "<li>A result of not flagged does not show that the file is authentic.</li>",
        f"<li>{_count(report.get('findings_count', 0), 'moment')} in the file crossed a flag threshold "
        f"(out of {_count(report.get('video_segments', 0), 'video segment')} and "
        f"{_count(report.get('audio_segments', 0), 'audio segment')} scored).</li>",
        _independent_note(report),
        "<li>This report is unsigned and contains no examiner opinion.</li></ul>",
        _timeline(report),
        "<h3>File examined</h3><dl>",
        f"<dt>File name</dt><dd>{_e(f.get('filename'))}</dd>",
        f'<dt>SHA-256</dt><dd class="hash">{_e(f.get("sha256"))}</dd>',
        f"<dt>Size</dt><dd>{f.get('size_bytes', 0):,} bytes</dd>",
        f"<dt>Contains</dt><dd>{_e(' and '.join(kinds) or 'no audio or video stream')}"
        + (f", {media['duration_seconds']:.1f} s" if media.get("duration_seconds") else "") + "</dd>",
        "</dl></section>",
    ]
    return "".join(parts)


def _modules(report: dict) -> str:
    conf = report["confidence"]
    rows = "".join(
        f"<tr><td>{_e(name)}</td><td>{_num(s, 3)}</td>"
        f"<td>{_e(CALIBRATION_TEXT.get(conf.get('module_calibration', {}).get(name), conf.get('module_calibration', {}).get(name)))}</td></tr>"
        for name, s in (conf.get("breakdown") or {}).items())
    used = ", ".join(_e(m) for m in report.get("modules_used", []) if m) or "none"
    thr = conf.get("val_threshold_used_for_band")
    return ("<h3>Score breakdown</h3><div class='scroll'><table><tr><th>Module</th><th>Score</th>"
            f"<th>Calibration</th></tr>{rows or '<tr><td colspan=3>No module produced a score.</td></tr>'}"
            f"</table></div><p class='small'>Modules run: {used}. Overall score: "
            f"{_num(conf.get('overall_score'), 3)}. Decision band: {_e(conf.get('decision_band'))} "
            f"(validation threshold {_num(thr, 3) if thr is not None else 'none'}). "
            f"{_e(conf.get('calibration_note'))}</p>" + _coverage(report))


def _findings(report: dict) -> str:
    findings = report.get("findings", [])
    if not findings:
        return "<h3>Flagged moments</h3><p>No segment or frame crossed a flag threshold.</p>"
    shown = sorted(findings, key=lambda x: x["anomaly_score"], reverse=True)[:MAX_FINDINGS]
    rows = "".join(
        f"<tr><td>{_e(x['module'])}</td><td>{_num(x['segment_seconds'][0])} to "
        f"{_num(x['segment_seconds'][1])} s</td><td>{_num(x['anomaly_score'], 3)}</td>"
        f"<td>{_e(', '.join(x['anomaly_types']))}</td></tr>" for x in shown)
    more = (f"<p class='small'>Showing the {MAX_FINDINGS} highest of {len(findings)}; all are in the "
            "JSON report.</p>" if len(findings) > MAX_FINDINGS else "")
    return ("<h3>Flagged moments</h3><div class='scroll'><table><tr><th>Module</th><th>Time</th>"
            f"<th>Score</th><th>Indicator</th></tr>{rows}</table></div>{more}")


def _metrics_table(title: str, sets: dict) -> str:
    """One validation table; each figure is marked against the 85% / 10% targets."""
    has_auc = any(m.get("auc") is not None for m in sets.values())
    rows = []
    for name, m in sets.items():
        acc, fpr = m.get("accuracy"), m.get("fpr")
        acc_ok = "" if acc is None else (" <span class='pass'>meets</span>" if acc >= 0.85
                                         else " <span class='miss'>misses</span>")
        fpr_ok = "" if fpr is None else (" <span class='pass'>meets</span>" if fpr < 0.10
                                         else " <span class='miss'>misses</span>")
        auc = f"<td>{_num(m.get('auc'), 3)}</td>" if has_auc else ""
        rows.append(f"<tr><td>{_e(name)}</td>{auc}"
                    f"<td>{_pct(acc)}{_ci(m.get('accuracy_ci95'))}{acc_ok}</td>"
                    f"<td>{_pct(fpr)}{_ci(m.get('fpr_ci95'))}{fpr_ok}</td></tr>")
    return (f"<div class='keep'><p><b>{_e(title)}</b></p><div class='scroll'><table><tr>"
            f"<th>Test set</th>{'<th>AUC</th>' if has_auc else ''}<th>Accuracy (95% CI)</th>"
            f"<th>False-positive rate (95% CI)</th></tr>{''.join(rows)}</table></div></div>")


def _validation(report: dict) -> str:
    v = report.get("validation_summary") or {}
    audio = v.get(AUDIO_SETS)
    if not any(isinstance(v.get(key), dict) for key, _ in VALIDATION_SETS) and not isinstance(audio, dict):
        note = v.get("note") or "No validation summary is bundled with this build."
        return f"<h3>Known error rates</h3><p>{_e(note)}</p>"
    targets = v.get("targets", {})
    parts = ["<h3>Known error rates</h3>",
             f"<p class='small'>Status: {_e(v.get('status'))}. Targets: accuracy "
             f"{_e(targets.get('accuracy'))}, false-positive rate {_e(targets.get('false_positive_rate'))}. "
             "Fixed threshold 0.5.</p>",
             f"<p class='small'>Video model: {_e(v.get('model'))}.</p>"]
    parts += [_metrics_table(title, v[key]) for key, title in VALIDATION_SETS if isinstance(v.get(key), dict)]
    if v.get("conclusion"):
        parts.append(f"<div class='callout info'>{_e(v['conclusion'])}</div>")
    if isinstance(audio, dict):
        parts += [f"<p class='small'>Audio model: {_e(v.get('audio_model'))}.</p>",
                  _metrics_table("Audio model test sets", audio)]
        if v.get("audio_conclusion"):
            parts.append(f"<div class='callout info'>{_e(v['audio_conclusion'])}</div>")
    return "".join(parts)


def _custody(report: dict, rid: str | None) -> str:
    f = report["file"]
    wc = (report.get("examination", {}).get("5.4_results_and_details", {}) or {}).get("working_copy") or {}
    links = (f" Full trail: <a href='/report/{_e(rid)}/audit'>audit log</a>, "
             f"<a href='/report/{_e(rid)}.json'>JSON report</a>.") if rid else ""
    return ("<h3>Chain of custody</h3><dl>"
            f'<dt>Original SHA-256</dt><dd class="hash">{_e(f.get("sha256"))}</dd>'
            f'<dt>Working copy SHA-256</dt><dd class="hash">{_e(wc.get("sha256") or "not recorded")}</dd>'
            f"<dt>Copy matches original</dt><dd>{_val(wc.get('matches_original')) if wc else 'not recorded'}</dd>"
            f"</dl><p class='small'>All analysis ran on the hash-verified working copy.{links}</p>")


def _examination(report: dict) -> str:
    exam = report.get("examination")
    if not exam:
        return ""
    parts = ["<h3>Examination record (SWGDE 18-Q-002 section 5)</h3>"]
    for key, section in exam.items():
        rows = "".join(f"<dt>{_e(k.replace('_', ' ').capitalize())}</dt><dd>{_val(v)}</dd>"
                       for k, v in section.items())
        parts.append(f"<p><b>{_e(SECTION_TITLES.get(key, key))}</b></p><dl>{rows}</dl>")
    missing = report.get("incomplete_required_fields") or []
    if missing:
        parts.append("<div class='callout'>Fields the examiner must complete before release: "
                     + ", ".join(f"<code>{_e(m)}</code>" for m in missing) + "</div>")
    return "".join(parts)


def _consistency(report: dict) -> str:
    c = report.get("consistency_check") or {}
    rows = "".join(f"<tr><td>{_e(x.get('check', '').replace('_', ' '))}</td>"
                   f"<td>{_e(x.get('status', '').replace('_', ' '))}</td><td>{_e(x.get('detail'))}</td></tr>"
                   for x in c.get("checks", []))
    table = (f"<div class='scroll'><table><tr><th>Check</th><th>Status</th><th>Detail</th></tr>{rows}"
             "</table></div>") if rows else "<p>No statement fields were provided to check.</p>"
    flag = "<div class='callout'>At least one check needs review.</div>" if c.get("any_review_needed") else ""
    return (f"<h3>Statement and metadata consistency (prototype)</h3>{flag}{table}"
            f"<p class='small'>{_e(c.get('phase_2_note'))}</p>")


def _tier2(report: dict, rid: str | None) -> str:
    limits = "".join(f"<li>{_e(x)}</li>" for x in report.get("limitations", []))
    return ('<section class="card tier2"><div class="tier">Tier 2: technical detail for analysts</div>'
            "<h2>How the result was reached</h2>"
            + _modules(report) + _findings(report) + _validation(report) + _custody(report, rid)
            + _consistency(report) + _examination(report)
            + f"<h3>Limitations</h3><ul>{limits}</ul>"
            f"<p><i>{_e(report.get('disclosure_note'))}</i></p></section>")


def render_page(report: dict, rid: str | None = None, banner: str = "", header: str = "",
                extra_css: str = "") -> str:
    """The whole report as one HTML document. `banner` and `header` are trusted HTML."""
    general = (report.get("examination") or {}).get("5.1_general", {})
    auth = (report.get("examination") or {}).get("5.7_authorization", {})
    nav = (f"<div class='nav'><a href='/'>Analyse another file</a><a href='/report/{_e(rid)}.json'>JSON</a>"
           f"<a href='/report/{_e(rid)}/audit'>Audit log</a><span class='noprint'>Print or save as PDF "
           "with your browser's print command.</span></div>") if rid else ""
    case = general.get("case_identifier")
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>DeepTrace report {_e(report['file'].get('sha256', '')[:12])}</title>"
        f"<style>{CSS}{extra_css}</style></head><body>{header}<main>{banner}{nav}"
        f"<p class='meta'>DeepTrace report v{_e(report.get('report_version'))} · generated "
        f"{_e(general.get('report_date_utc', 'date not recorded'))}"
        + (f" · case {_val(case)}" if case else "") + "</p>"
        f"<h1>{_e(general.get('title', 'DeepTrace Synthetic Media Analysis Report'))}</h1>"
        f"<p class='status'>{_e(auth.get('status', 'UNSIGNED'))}</p>"
        + _tier1(report) + _tier2(report, rid)
        + "<footer>Single document. Generated by DeepTrace from report.json; the JSON report and the "
        "audit log are the record of this analysis.</footer></main></body></html>")
