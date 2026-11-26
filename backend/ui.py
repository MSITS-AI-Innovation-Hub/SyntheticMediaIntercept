"""Pages of the web service: one layout and look shared with the report page.

Everything is server-rendered and works without JavaScript. /static/app.js adds
drag and drop, checks before upload, an upload progress bar and live analysis
steps. Every value from a user or a report is HTML-escaped. The pages keep the
service's Content-Security-Policy: inline styles only, scripts from this origin.
"""
from __future__ import annotations

import html
import json

from .report_html import CSS as BASE_CSS

UI_CSS = """
.site{background:var(--card);border-bottom:1px solid var(--line)}
.site .bar{max-width:60rem;margin:0 auto;padding:.7rem 1rem;display:flex;align-items:center;gap:1rem;flex-wrap:wrap}
.brand{font-weight:800;font-size:1.15rem;letter-spacing:.01em;color:var(--fg);text-decoration:none;display:flex;align-items:center;gap:.5rem}
.brand .mark{display:inline-grid;place-items:center;width:1.7rem;height:1.7rem;border-radius:7px;background:var(--accent);color:var(--card);font-size:.9rem}
.site nav{display:flex;gap:1rem;align-items:center;margin-left:auto;font-size:.95rem}
.site nav a{text-decoration:none}.site nav a[aria-current]{font-weight:700;text-decoration:underline}
.site nav form{margin:0}
.linkbtn{background:none;border:none;color:var(--accent);font:inherit;cursor:pointer;padding:0}
.banner{background:var(--warn-bg);color:var(--fg);border:1px solid var(--warn);padding:.6rem .9rem;border-radius:8px;margin:1rem 0}
.lead{color:var(--muted);margin:.2rem 0 1rem}
.btn{display:inline-block;background:var(--accent);color:var(--card);border:none;border-radius:8px;padding:.7rem 1.4rem;
font:600 1rem system-ui,sans-serif;cursor:pointer;text-decoration:none}
.btn:hover{filter:brightness(1.08)}.btn:focus-visible,input:focus-visible,textarea:focus-visible{outline:3px solid var(--accent);outline-offset:2px}
label{display:block;font-weight:600;margin:.7rem 0 .2rem}
.hint{display:block;font-weight:400;color:var(--muted);font-size:.82rem;margin-top:.25rem}
details.section{border:1px solid var(--line);border-radius:10px;padding:.8rem 1rem;margin:1rem 0}
details.section summary{cursor:pointer}
input[type=text],input[type=password],input[type=date],input[type=search],textarea{width:100%;padding:.55rem .65rem;
border:1px solid var(--line);border-radius:8px;background:var(--bg);color:var(--fg);font:inherit}
textarea{min-height:5rem}
fieldset{border:1px solid var(--line);border-radius:10px;padding:.4rem 1rem 1rem;margin:1rem 0}
legend{font-weight:700;padding:0 .4rem}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:0 1rem}
@media (max-width:640px){.grid2{grid-template-columns:1fr}}
.dropzone{display:block;border:2px dashed var(--line);border-radius:12px;padding:2rem 1rem;text-align:center;cursor:pointer;
background:var(--bg);transition:border-color .15s,background .15s}
.dropzone.over,.dropzone:hover{border-color:var(--accent)}
.dropzone .big{font-size:1.1rem;font-weight:700;display:block}
.dropzone input[type=file]{margin-top:.8rem;max-width:100%}
.fileinfo{margin-top:.6rem;font-weight:600}
.error{color:var(--flag);background:var(--flag-bg);border-radius:8px;padding:.6rem .9rem;margin:1rem 0}
.steps{list-style:none;padding:0;margin:1rem 0}
.steps li{display:flex;gap:.7rem;align-items:center;padding:.55rem 0;border-bottom:1px solid var(--line)}
.steps .dot{width:1.3rem;height:1.3rem;border-radius:50%;border:2px solid var(--line);flex:none;display:grid;place-items:center;font-size:.75rem}
.steps li.active .dot{border-color:var(--accent);border-top-color:transparent;animation:spin 1s linear infinite}
.steps li.done .dot{background:var(--ok);border-color:var(--ok);color:var(--card)}
.steps li.skipped{color:var(--muted)}
@keyframes spin{to{transform:rotate(360deg)}}
@media (prefers-reduced-motion:reduce){.steps li.active .dot{animation:none;border-top-color:var(--accent)}}
progress{width:100%;height:.6rem}
.login{max-width:24rem;margin:3rem auto}
.empty{color:var(--muted);text-align:center;padding:2rem}
.toolbar{display:flex;gap:.6rem;align-items:center;flex-wrap:wrap;margin:.5rem 0 1rem}
.toolbar input{flex:1;min-width:12rem}
@media print{.site{display:none}}
td.mono{white-space:nowrap}
td.mono,.mono{font-family:ui-monospace,SFMono-Regular,Menlo,monospace;font-size:.82rem}
"""

CONTEXT_GROUPS = (
    ("Case", (
        ("case_id", "Case or incident number", "Printed on the report and used to find it later."),
        ("organization", "Examining organization", ""),
        ("request_purpose", "Purpose of the request", "Default: assess the file for signs of synthetic manipulation."),
        ("request_authority", "Authority for the request", "For example a warrant, consent or policy reference."),
        ("request_date", "Date of request", ""),
    )),
    ("Requestor", (
        ("requestor_name", "Requestor name", ""),
        ("requestor_organization", "Requestor organization", ""),
    )),
    ("Chain of custody", (
        ("submitter", "Submitted by", ""),
        ("collection_method", "How the file was collected", "For example body-cam export, phone extraction, CCTV export."),
        ("date_collected", "Date collected", ""),
    )),
)
STATEMENT_FIELDS = (
    ("claimed_source", "Claimed device or source", "For example the camera or phone model in the statement."),
    ("claimed_time", "Claimed date and time", "Compared with the time stored in the file, when present."),
    ("claimed_conditions", "Claimed conditions", "For example weather or temperature in the statement."),
)
DATE_FIELDS = {"request_date", "date_collected"}
STEPS = (("upload", "Uploading the file"), ("hashed", "SHA-256 fingerprint recorded"),
         ("working_copy", "Working copy made and verified"), ("video", "Video checked by the face model"),
         ("audio", "Audio checked by the voice model"), ("report", "Report written"))


def _e(value) -> str:
    return html.escape("" if value is None else str(value))


def header(user: str | None, active: str = "") -> str:
    nav = ""
    if user:
        links = (("new", "/", "New analysis"), ("reports", "/reports", "Reports"))
        current = " aria-current='page'"
        nav = "<nav aria-label='Main'>" + "".join(
            f"<a href='{href}'{current if key == active else ''}>{label}</a>"
            for key, href, label in links) + (
            f"<span class='small'>{_e(user)}</span><form method='post' action='/logout'>"
            "<button class='linkbtn'>Sign out</button></form></nav>")
    return ("<header class='site'><div class='bar'><a class='brand' href='/'><span class='mark' aria-hidden='true'>DT"
            f"</span>DeepTrace</a>{nav}</div></header>")


def layout(title: str, body: str, user: str | None = None, banner: str = "", active: str = "",
           script: bool = False) -> str:
    js = "<script src='/static/app.js' defer></script>" if script else ""
    return ("<!doctype html><html lang='en'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>{_e(title)} · DeepTrace</title><style>{BASE_CSS}{UI_CSS}</style>{js}</head><body>"
            f"{header(user, active)}<main>{banner}{body}</main></body></html>")


def login_page(banner: str, message: str = "") -> str:
    msg = f"<p class='error' role='alert'>{_e(message)}</p>" if message else ""
    return layout("Sign in", (
        "<section class='card login'><h1>Sign in</h1>"
        "<p class='lead'>Synthetic media analysis for audio and video evidence.</p>" + msg +
        "<form method='post' action='/login'>"
        "<label for='u'>User name</label><input type='text' id='u' name='username' autocomplete='username' required>"
        "<label for='p'>Password</label><input type='password' id='p' name='password' "
        "autocomplete='current-password' required>"
        "<p><button class='btn'>Sign in</button></p></form></section>"), banner=banner)


def _field(name: str, label: str, hint: str) -> str:
    kind = "date" if name in DATE_FIELDS else "text"
    hint_html = f"<span class='hint' id='{name}-hint'>{_e(hint)}</span>" if hint else ""
    described = f" aria-describedby='{name}-hint'" if hint else ""
    return (f"<div><label for='{name}'>{_e(label)}</label>"
            f"<input type='{kind}' id='{name}' name='{name}'{described}>{hint_html}</div>")


def upload_page(user: str, banner: str, max_bytes: int, allowed: set[str]) -> str:
    kinds = ", ".join(sorted(x.lstrip(".").upper() for x in allowed))
    groups = "".join(f"<fieldset><legend>{_e(title)}</legend><div class='grid2'>"
                     + "".join(_field(*f) for f in fields) + "</div></fieldset>"
                     for title, fields in CONTEXT_GROUPS)
    statement = ("<details class='section'><summary><b>Officer statement</b> (optional): checked against the "
                 "file's metadata"
                 "</summary><div class='grid2'>" + "".join(_field(*f) for f in STATEMENT_FIELDS) + "</div>"
                 "<label for='notes'>Notes<span class='hint'>Times and temperatures mentioned here are "
                 "extracted and checked too.</span></label><textarea id='notes' name='notes'></textarea></details>")
    steps = "".join(f"<li data-step='{key}'><span class='dot' aria-hidden='true'></span>{_e(label)}</li>"
                    for key, label in STEPS)
    return layout("New analysis", (
        "<h1>New analysis</h1><p class='lead'>DeepTrace looks for signs of synthetic manipulation in the face "
        "and the voice. It reports observations and scores, not a verdict, and never changes the file.</p>"
        f"<form id='upload-form' class='card' method='post' action='/analyze' enctype='multipart/form-data' "
        f"data-max-bytes='{max_bytes}' data-allowed='{_e(','.join(sorted(allowed)))}'>"
        "<label class='dropzone' id='dropzone' for='media'><span class='big'>Drop a file here or choose one</span>"
        f"<span class='hint'>{_e(kinds)}, up to {max_bytes // (1 << 20)} MB</span>"
        f"<input type='file' id='media' name='media' accept='{_e(','.join(sorted(allowed)))}' required>"
        "<span class='fileinfo' id='file-info' aria-live='polite'></span></label>"
        "<div id='form-error' class='error' role='alert' hidden></div>"
        f"{groups}{statement}"
        "<p><button class='btn' id='submit'>Analyse</button></p></form>"
        "<section id='progress' class='card' hidden aria-live='polite'><h2>Analysing</h2>"
        "<p class='lead' id='progress-note'>Keep this page open. Large videos can take a minute.</p>"
        f"<progress id='upload-bar' max='1' value='0'></progress><ol class='steps'>{steps}</ol>"
        "<div id='progress-error' class='error' role='alert' hidden></div></section>"),
        user=user, banner=banner, active="new", script=True)


BAND_LABELS = {"flagged_at_fixed_0.5": ("Flagged", "flag"), "inconclusive": ("Inconclusive", "warn"),
               "not_flagged": ("Not flagged", "ok"), "no_score": ("No score", "muted")}


def _report_row(r: dict) -> str:
    label, cls = BAND_LABELS.get(r["band"], BAND_LABELS["no_score"])
    score = "" if r["score"] is None else f"{r['score']:.3f}"
    return (f"<tr><td>{_e(r['case'])}</td><td><a href='/report/{_e(r['rid'])}'>{_e(r['file'])}</a></td>"
            f"<td><span class='pill {cls}'>{_e(label)}</span></td><td>{score}</td>"
            f"<td class='mono'>{_e(r['date'])}</td></tr>")


def reports_page(user: str, banner: str, rows: list[dict], query: str) -> str:
    if rows:
        body = ("<div class='scroll'><table><tr><th>Case</th><th>File</th><th>Result</th><th>Score</th>"
                "<th>Generated (UTC)</th></tr>" + "".join(_report_row(r) for r in rows) + "</table></div>")
    else:
        body = f"<p class='empty'>{'No reports match.' if query else 'No reports yet.'}</p>"
    return layout("Reports", (
        "<h1>Reports</h1><form class='toolbar' method='get' action='/reports' role='search'>"
        f"<input type='search' name='q' value='{_e(query)}' placeholder='Search by case, file name or hash' "
        "aria-label='Search reports'><button class='btn'>Search</button></form>"
        f"<section class='card'>{body}</section>"), user=user, banner=banner, active="reports")


AUDIT_LABELS = {
    "ingest": "File received and SHA-256 fingerprint recorded",
    "officer_context_recorded": "Case and statement fields recorded",
    "working_copy_created": "Working copy made; fingerprint compared with the original",
    "video_analysis": "Video analysed", "video_fallback": "Video model could not run; fallback used",
    "audio_analysis": "Audio analysed", "audio_fallback": "Audio model could not run; fallback used",
    "previous_report_archived": "Earlier report of this file archived",
    "report_generated": "Report written and its SHA-256 recorded",
}


def audit_page(user: str, banner: str, rid: str, events: list[dict]) -> str:
    def details(ev: dict) -> str:
        skip = {"timestamp", "event"}
        return "; ".join(f"{_e(k)}: <span class='mono'>{_e(v)}</span>" for k, v in ev.items()
                         if k not in skip and v not in (None, "", [], {}))
    rows = "".join(f"<tr><td class='mono'>{_e(ev.get('timestamp'))}</td>"
                   f"<td><b>{_e(AUDIT_LABELS.get(ev.get('event'), ev.get('event')))}</b>"
                   f"<div class='small mono'>{_e(ev.get('event'))}</div></td><td class='small'>{details(ev)}</td></tr>"
                   for ev in events)
    return layout("Audit log", (
        f"<p class='small'><a href='/report/{_e(rid)}'>Back to the report</a> · "
        f"<a href='/report/{_e(rid)}/audit.jsonl'>Raw audit log (JSON lines)</a></p>"
        "<h1>Chain of custody</h1><p class='lead'>Every step recorded for this file, in order. The log is "
        "append-only: each analysis of the same file adds to it.</p>"
        "<section class='card'><div class='scroll'><table><tr><th>Time (UTC)</th><th>Event</th><th>Details</th>"
        f"</tr>{rows}</table></div></section>"), user=user, banner=banner, active="reports")


def parse_audit(text: str) -> list[dict]:
    out = []
    for line in text.splitlines():
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            out.append({"event": "unreadable_line", "raw": line[:200]})
    return out
