"""Pages of the web service, in the same console look as the report.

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
.app{display:grid;grid-template-columns:15rem 1fr;min-height:100vh}
.side{background:var(--panel);border-right:1px solid var(--line);padding:1.1rem .9rem;display:flex;flex-direction:column;
gap:1.4rem;position:sticky;top:0;height:100vh}
.brand{display:flex;align-items:center;gap:.6rem;font-weight:800;font-size:1.12rem;color:var(--fg);text-decoration:none;
letter-spacing:.01em;padding:.2rem .4rem}
.brand svg{width:1.9rem;height:1.9rem;flex:none}
.brand small{display:block;font:600 .62rem var(--mono);letter-spacing:.14em;color:var(--accent);text-transform:uppercase}
.side nav{display:flex;flex-direction:column;gap:.2rem}
.side nav a{display:flex;align-items:center;gap:.7rem;padding:.55rem .7rem;border-radius:9px;color:var(--muted);
text-decoration:none;font-weight:550;border:1px solid transparent}
.side nav a:hover{color:var(--fg);background:var(--card)}
.side nav a[aria-current]{color:var(--fg);background:rgba(56,189,248,.1);border-color:rgba(56,189,248,.3)}
.side nav a[aria-current] svg{color:var(--accent)}
.side .grow{flex:1}
.who{border-top:1px solid var(--line);padding-top:.9rem;font-size:.84rem;color:var(--muted)}
.who b{color:var(--fg);display:block}
.ico{width:1.15rem;height:1.15rem;flex:none;fill:none;stroke:currentColor;stroke-width:1.8;stroke-linecap:round;
stroke-linejoin:round}
.linkbtn{background:none;border:none;color:var(--muted);font:inherit;cursor:pointer;padding:.4rem 0;display:flex;
gap:.5rem;align-items:center}.linkbtn:hover{color:var(--flag)}
.content{min-width:0}
.topbar{display:flex;align-items:center;justify-content:space-between;gap:1rem;padding:.9rem 1.5rem;
border-bottom:1px solid var(--line);background:var(--topbar);backdrop-filter:blur(8px);position:sticky;top:0;z-index:5}
.topbar .crumbs{font:.8rem var(--mono);color:var(--muted)}.topbar .crumbs b{color:var(--fg)}
.live{display:inline-flex;align-items:center;gap:.45rem;font:.74rem var(--mono);color:var(--ok)}
.live:before{content:"";width:.5rem;height:.5rem;border-radius:50%;background:var(--ok);box-shadow:0 0 0 3px var(--ok-bg)}
.banner{background:var(--warn-bg);color:var(--fg);border:1px solid rgba(251,191,36,.35);padding:.6rem .9rem;
border-radius:10px;margin:0 0 1rem;font-size:.88rem}
.lead{color:var(--muted);margin:.2rem 0 1rem}
.btn{display:inline-flex;align-items:center;gap:.5rem;background:linear-gradient(180deg,#4cc6fb,#22a6e6);color:#04111b;
border:none;border-radius:10px;padding:.7rem 1.4rem;font:700 .95rem system-ui,sans-serif;cursor:pointer;
text-decoration:none;box-shadow:0 6px 18px rgba(56,189,248,.25)}
.btn:hover{filter:brightness(1.08)}
.btn:focus-visible,input:focus-visible,textarea:focus-visible,a:focus-visible,summary:focus-visible{
outline:2px solid var(--accent);outline-offset:2px}
label{display:block;font-weight:600;font-size:.86rem;margin:.75rem 0 .3rem}
.hint{display:block;font-weight:400;color:var(--muted);font-size:.78rem;margin-top:.3rem}
input[type=text],input[type=password],input[type=date],input[type=search],textarea{width:100%;padding:.6rem .7rem;
border:1px solid var(--line);border-radius:9px;background:var(--bg);color:var(--fg);font:inherit}
input:hover,textarea:hover{border-color:var(--line-strong)}
textarea{min-height:5rem}
fieldset{border:1px solid var(--line);border-radius:12px;padding:.4rem 1rem 1rem;margin:1rem 0;background:var(--inset)}
legend{font:600 .72rem var(--mono);letter-spacing:.12em;text-transform:uppercase;color:var(--accent);padding:0 .4rem}
details.section{border:1px solid var(--line);border-radius:12px;padding:.8rem 1rem;margin:1rem 0;background:var(--inset)}
details.section summary{cursor:pointer}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:0 1rem}
.dropzone{display:flex;flex-direction:column;align-items:center;gap:.35rem;border:1.5px dashed var(--line-strong);border-radius:14px;
padding:2.2rem 1rem;text-align:center;cursor:pointer;background:radial-gradient(ellipse at top,rgba(56,189,248,.08),transparent 70%);
transition:border-color .2s,background .2s,transform .2s}
.dropzone:hover{border-color:var(--accent)}
.dropzone.over{border-color:var(--accent);background:rgba(56,189,248,.12);transform:scale(1.01)}
.dropzone .ico{width:2.4rem;height:2.4rem;color:var(--accent)}
.dropzone .big{font-size:1.08rem;font-weight:700}
.dropzone input[type=file]{margin-top:.6rem;max-width:100%;color:var(--muted);font:inherit;font-size:.85rem}
.dropzone input[type=file]::file-selector-button{font:600 .85rem var(--sans,inherit);margin-right:.7rem;padding:.45rem .9rem;border-radius:9px;border:1px solid var(--line-strong);background:var(--card);color:var(--fg);cursor:pointer}
.dropzone input[type=file]::file-selector-button:hover{border-color:var(--accent);color:var(--accent)}
.quick{display:grid;grid-template-columns:minmax(0,1fr) auto;column-gap:1rem;margin:1.1rem 0 .4rem}.quick>div{display:contents}
.quick>div>*{grid-column:1}.quick .btn{grid-column:2;grid-row:2;align-self:center;white-space:nowrap}
details.more>summary{font-size:.92rem}details.more fieldset{background:transparent}
@media (max-width:640px){.quick{grid-template-columns:minmax(0,1fr)}.quick .btn{grid-column:1;grid-row:auto;margin-top:.8rem;justify-content:center;text-align:center}}
.fileinfo{margin-top:.4rem;font:600 .86rem var(--mono);color:var(--accent)}
.error{color:var(--flag);background:var(--flag-bg);border:1px solid rgba(248,113,113,.35);border-radius:10px;
padding:.6rem .9rem;margin:1rem 0}
.steps{list-style:none;padding:0;margin:1rem 0}
.steps li{display:flex;gap:.8rem;align-items:center;padding:.65rem .2rem;border-bottom:1px solid var(--line);
color:var(--muted);transition:color .3s,transform .3s}
.steps .dot{width:1.4rem;height:1.4rem;border-radius:50%;border:2px solid var(--line);flex:none;display:grid;
place-items:center;font-size:.75rem;transition:background .3s,border-color .3s}
.steps li.active{color:var(--fg);transform:translateX(4px)}
.steps li.active .dot{border-color:var(--accent);border-top-color:transparent;animation:spin 1s linear infinite}
.steps li.done{color:var(--fg)}.steps li.done .dot{background:var(--ok);border-color:var(--ok);color:#04111b}
.steps li.skipped{opacity:.5}
@keyframes spin{to{transform:rotate(360deg)}}
progress{width:100%;height:.5rem;accent-color:var(--accent)}
.stats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:1rem;margin:0 0 1rem}
.stat{background:linear-gradient(180deg,var(--card-2),var(--card));border:1px solid var(--line);border-radius:14px;
padding:1rem 1.1rem;position:relative;overflow:hidden}
.stat b{display:block;font:700 2rem/1.1 var(--mono);margin:.25rem 0}
.stat span{font-size:.8rem;color:var(--muted)}
.stat:after{content:"";position:absolute;left:0;right:0;bottom:0;height:3px;background:var(--accent)}
.stat.flag:after{background:var(--flag)}.stat.warn:after{background:var(--warn)}.stat.ok:after{background:var(--ok)}
.stat.flag b{color:var(--flag)}.stat.warn b{color:var(--warn)}.stat.ok b{color:var(--ok)}
.dash{display:grid;grid-template-columns:minmax(0,1.35fr) minmax(0,1fr);gap:1rem;align-items:start}
.dash .card,.dash>div{margin:0;min-width:0}
.login-wrap{min-height:100vh;max-width:none;margin:0;box-sizing:border-box;display:grid;place-items:center;padding:1rem;
background:radial-gradient(ellipse at 20% 0%,rgba(56,189,248,.12),transparent 55%),
radial-gradient(ellipse at 90% 100%,rgba(129,140,248,.12),transparent 55%),var(--bg)}
.login{width:min(26rem,100%)}
.login .brand{justify-content:center;font-size:1.4rem;margin-bottom:.4rem}
.login .card{padding:1.6rem}
.center{text-align:center}
.empty{color:var(--muted);text-align:center;padding:2rem}
.toolbar{display:flex;gap:.6rem;align-items:center;flex-wrap:wrap;margin:.5rem 0 1rem}
.toolbar input{flex:1;min-width:12rem}
td.mono{white-space:nowrap}
td.mono,.mono{font-family:var(--mono);font-size:.8rem}
@media (max-width:640px){.stack,.stack tbody,.stack tr,.stack td{display:block}.stack tr.head{display:none}
.stack tr{padding:.7rem 0;border-bottom:1px solid var(--line)}.stack tr:last-child{border-bottom:0}
.stack td{border:0;padding:.1rem 0;overflow-wrap:anywhere}.stack td.mono{color:var(--muted);white-space:normal}}
@media (max-width:1100px){.dash{grid-template-columns:minmax(0,1fr)}}
@media (max-width:860px){.app{grid-template-columns:minmax(0,1fr);align-content:start}.side{position:sticky;top:0;z-index:10;height:auto;
flex-direction:row;flex-wrap:wrap;align-items:center;gap:.3rem .6rem;padding:.55rem .8rem}
.brand{font-size:1rem}.brand svg{width:1.5rem;height:1.5rem}.brand small,.who-label,.live{display:none}
.side nav{flex-direction:row;gap:.1rem;order:3;width:100%}.side nav a{padding:.35rem .55rem;font-size:.88rem}
.side .grow{display:none}.who{border:none;padding:0;margin-left:auto}
.stats{grid-template-columns:repeat(2,minmax(0,1fr))}.grid2{grid-template-columns:minmax(0,1fr)}
.topbar{position:static;padding:.6rem 1rem}}
@media (prefers-reduced-motion:reduce){.steps li.active .dot{animation:none;border-top-color:var(--accent)}
.dropzone,.steps li{transition:none}}
.iconbtn{display:inline-grid;place-items:center;width:2.1rem;height:2.1rem;border-radius:9px;border:1px solid var(--line);
background:var(--card);color:var(--muted);cursor:pointer}.iconbtn:hover{color:var(--accent);border-color:var(--accent)}
:root[data-theme=light] .i-sun,:root[data-theme=dark] .i-moon{display:none}
.top-right{display:flex;align-items:center;gap:.8rem}
.skip{position:absolute;left:-999px;top:.5rem;z-index:50;background:var(--accent);color:#04111b;padding:.5rem .8rem;
border-radius:8px;font-weight:700}.skip:focus{left:.5rem}
.corner{position:fixed;top:1rem;right:1rem}
@media print{.side,.topbar,.iconbtn,.skip{display:none}.app{display:block}}
"""

ICONS = {
    "dashboard": "<path d='M3 3h7v9H3zM14 3h7v5h-7zM14 12h7v9h-7zM3 16h7v5H3z'/>",
    "new": "<path d='M12 16V4M7 9l5-5 5 5M4 20h16'/>",
    "cases": "<path d='M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z'/>",
    "out": "<path d='M15 17l5-5-5-5M20 12H9M12 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h7'/>",
    "upload": "<path d='M7 18a5 5 0 0 1-.9-9.9A6 6 0 0 1 17.6 8 4.5 4.5 0 0 1 17 18M12 12v9M8.5 15.5 12 12l3.5 3.5'/>",
}
MARK = ("<svg viewBox='0 0 32 32' aria-hidden='true'><defs><linearGradient id='mk' x1='0' y1='0' x2='1' y2='1'>"
        "<stop offset='0' stop-color='#38bdf8'/><stop offset='1' stop-color='#818cf8'/></linearGradient></defs>"
        "<path d='M16 2l11 4.5v8.2c0 7.1-4.8 12.3-11 15.3C9.8 27 5 21.8 5 14.7V6.5z' fill='url(#mk)'/>"
        "<path d='M10.5 16.2l3.6 3.6 7.4-7.6' fill='none' stroke='#04111b' stroke-width='2.6' "
        "stroke-linecap='round' stroke-linejoin='round'/></svg>")

THEME_JS = "<script src='/static/theme.js'></script>"
SUN = ("<svg class='ico i-sun' viewBox='0 0 24 24' aria-hidden='true'><circle cx='12' cy='12' r='4'/>"
       "<path d='M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4'/></svg>")
MOON = ("<svg class='ico i-moon' viewBox='0 0 24 24' aria-hidden='true'>"
        "<path d='M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z'/></svg>")
TOGGLE = ("<button class='iconbtn' type='button' data-theme-toggle hidden aria-label='Switch between light and dark "
          f"theme' title='Light or dark theme'>{SUN}{MOON}</button>")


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
BAND_LABELS = {"flagged_at_fixed_0.5": ("Flagged", "flag"), "inconclusive": ("Inconclusive", "warn"),
               "not_flagged": ("Not flagged", "ok"), "no_score": ("No score", "muted")}



def _case_cards(s: str) -> str:
    """Case rows as small cards: case and result, then file, then score and date."""
    return (f"{s},{s} tbody{{display:block}}{s} tr.head{{display:none}}"
            f"{s} tr{{display:grid;grid-template-columns:minmax(0,1fr) auto;grid-template-areas:'case res' 'file file' 'score date';"
            f"gap:.25rem .75rem;align-items:center;padding:.75rem 0;border-bottom:1px solid var(--line)}}"
            f"{s} tr:last-child{{border-bottom:0}}{s} td{{border:0;padding:0}}{s} .c-case{{grid-area:case;font-weight:600}}"
            f"{s} .c-res{{grid-area:res;justify-self:end}}{s} .c-file{{grid-area:file;overflow-wrap:anywhere}}"
            f"{s} .c-score{{grid-area:score;color:var(--muted)}}{s} .c-score:not(:empty)::before{{content:attr(data-label) ' '}}"
            f"{s} .c-date{{grid-area:date;justify-self:end;color:var(--muted)}}")


UI_CSS += _case_cards(".cases.compact") + "@media (max-width:640px){" + _case_cards(".cases") + "}"


def _e(value) -> str:
    return html.escape("" if value is None else str(value))


def icon(name: str) -> str:
    return f"<svg class='ico' viewBox='0 0 24 24' aria-hidden='true'>{ICONS[name]}</svg>"


def shell_open(user: str | None, active: str = "", crumbs: str = "") -> str:
    """Sidebar and top bar around a signed-in page; close with shell_close()."""
    links = (("dashboard", "/", "Dashboard", "dashboard"), ("new", "/#new", "New analysis", "new"),
             ("reports", "/reports", "Cases", "cases"))
    current = " aria-current='page'"
    nav = "".join(f"<a href='{href}'{current if key == active else ''}>{icon(ico)}{label}</a>"
                  for key, href, label, ico in links)
    return ("<a class='skip' href='#main'>Skip to content</a><div class='app'><aside class='side'>"
            "<a class='brand' href='/'>" + MARK
            + "<span>DeepTrace<small>Media forensics</small></span></a>"
            f"<nav aria-label='Main'>{nav}</nav><div class='grow'></div>"
            f"<div class='who'><span class='who-label'>Signed in as<b>{_e(user)}</b></span><form method='post' action='/logout'>"
            f"<button class='linkbtn'>{icon('out')}Sign out</button></form></div></aside>"
            f"<div class='content'><div class='topbar'><span class='crumbs'>{crumbs}</span>"
            f"<span class='top-right'><span class='live'>Analyser online</span>{TOGGLE}</span></div>")


def shell_close() -> str:
    return "</div></div>"


def layout(title: str, body: str, user: str | None = None, banner: str = "", active: str = "",
           script: bool = False, crumbs: str = "") -> str:
    js = "<script src='/static/app.js' defer></script>" if script else ""
    inner = f"<main id='main'>{banner}{body}</main>"
    page = (shell_open(user, active, crumbs) + inner + shell_close()) if user else inner
    return ("<!doctype html><html lang='en'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>{_e(title)} · DeepTrace</title>{THEME_JS}<style>{BASE_CSS}{UI_CSS}</style>{js}</head><body>"
            f"{page}</body></html>")


def login_page(banner: str, message: str = "") -> str:
    msg = f"<p class='error' role='alert'>{_e(message)}</p>" if message else ""
    return ("<!doctype html><html lang='en'><head><meta charset='utf-8'>"
            "<meta name='viewport' content='width=device-width,initial-scale=1'><title>Sign in · DeepTrace</title>"
            f"{THEME_JS}<style>{BASE_CSS}{UI_CSS}</style></head><body><span class='corner'>{TOGGLE}</span>"
            "<main id='main' class='login-wrap'><div class='login'>"
            f"<a class='brand' href='/'>{MARK}<span>DeepTrace<small>Media forensics</small></span></a>{banner}"
            "<section class='card'><h1>Sign in</h1>"
            "<p class='lead'>Synthetic media analysis for audio and video evidence.</p>" + msg +
            "<form method='post' action='/login'>"
            "<label for='u'>User name</label><input type='text' id='u' name='username' autocomplete='username' required>"
            "<label for='p'>Password</label><input type='password' id='p' name='password' "
            "autocomplete='current-password' required>"
            "<p><button class='btn'>Sign in</button></p></form></section>"
            "<p class='small center'>Every analysis is hashed and logged for chain of custody.</p>"
            "</div></main></body></html>")


def _field(name: str, label: str, hint: str) -> str:
    kind = "date" if name in DATE_FIELDS else "text"
    hint_html = f"<span class='hint' id='{name}-hint'>{_e(hint)}</span>" if hint else ""
    described = f" aria-describedby='{name}-hint'" if hint else ""
    return (f"<div><label for='{name}'>{_e(label)}</label>"
            f"<input type='{kind}' id='{name}' name='{name}'{described}>{hint_html}</div>")


def upload_card(max_bytes: int, allowed: set[str]) -> str:
    """The upload form and its live-progress panel (ids used by /static/app.js)."""
    kinds = ", ".join(sorted(x.lstrip(".").upper() for x in allowed))
    # The case number sits beside the button; everything else optional folds away below it.
    case = next(f for f in CONTEXT_GROUPS[0][1] if f[0] == "case_id")
    groups = "".join(f"<fieldset><legend>{_e(title)}</legend><div class='grid2'>"
                     + "".join(_field(*f) for f in fields if f[0] != "case_id") + "</div></fieldset>"
                     for title, fields in CONTEXT_GROUPS)
    statement = ("<fieldset><legend>Officer statement</legend><p class='hint'>Checked against the file's "
                 "metadata.</p><div class='grid2'>" + "".join(_field(*f) for f in STATEMENT_FIELDS)
                 + "</div><label for='notes'>Notes</label><textarea id='notes' name='notes' "
                 "aria-describedby='notes-hint'></textarea><span class='hint' id='notes-hint'>Times and "
                 "temperatures mentioned here are extracted and checked too.</span></fieldset>")
    more = ("<details class='section more'><summary><b>More case details</b> (optional): request, requestor, "
            f"chain of custody and officer statement</summary>{groups}{statement}</details>")
    steps = "".join(f"<li data-step='{key}'><span class='dot' aria-hidden='true'></span>{_e(label)}</li>"
                    for key, label in STEPS)
    return (
        f"<form id='upload-form' class='card' method='post' action='/analyze' enctype='multipart/form-data' "
        f"data-max-bytes='{max_bytes}' data-allowed='{_e(','.join(sorted(allowed)))}'>"
        "<h2 id='new'>New analysis</h2><p class='lead'>Looks for signs of synthetic manipulation in the face and "
        "the voice. It reports observations and scores, not a verdict, and never changes the file.</p>"
        f"<label class='dropzone' id='dropzone' for='media'>{icon('upload')}"
        "<span class='big'>Drop evidence here or choose a file</span>"
        f"<span class='hint'>{_e(kinds)} · up to {max_bytes // (1 << 20)} MB · hashed on arrival</span>"
        f"<input type='file' id='media' name='media' accept='{_e(','.join(sorted(allowed)))}' required>"
        "<span class='fileinfo' id='file-info' aria-live='polite'></span></label>"
        "<div id='form-error' class='error' role='alert' hidden></div>"
        f"<div class='quick'>{_field(*case)}<button class='btn' id='submit'>Analyse evidence</button></div>"
        f"{more}</form>"
        "<section id='progress' class='card' hidden aria-live='polite'><h2>Analysing</h2>"
        "<p class='lead' id='progress-note'>Keep this page open. Large videos can take a minute.</p>"
        f"<progress id='upload-bar' max='1' value='0'></progress><ol class='steps'>{steps}</ol>"
        "<div id='progress-error' class='error' role='alert' hidden></div></section>")


def _report_row(r: dict) -> str:
    label, cls = BAND_LABELS.get(r["band"], BAND_LABELS["no_score"])
    score = "" if r["score"] is None else f"{r['score']:.3f}"
    return (f"<tr><td class='c-case'>{_e(r['case'])}</td>"
            f"<td class='c-file'><a href='/report/{_e(r['rid'])}'>{_e(r['file'])}</a></td>"
            f"<td class='c-res'><span class='pill {cls}'>{_e(label)}</span></td>"
            f"<td class='mono c-score' data-label='Score'>{score}</td>"
            f"<td class='mono c-date'>{_e(r['date'])}</td></tr>")


def _table(rows: list[dict], empty: str, compact: bool = False) -> str:
    if not rows:
        return f"<p class='empty'>{_e(empty)}</p>"
    return (f"<div class='scroll'><table class='cases{' compact' if compact else ''}'><tr class='head'><th>Case</th><th>File</th><th>Result</th><th>Score</th>"
            "<th>Generated (UTC)</th></tr>" + "".join(_report_row(r) for r in rows) + "</table></div>")


def dashboard_page(user: str, banner: str, rows: list[dict], max_bytes: int, allowed: set[str]) -> str:
    def count(band: str) -> int:
        return sum(1 for r in rows if r["band"] == band)
    stats = (("", len(rows), "Analyses"), ("flag", count("flagged_at_fixed_0.5"), "Flagged"),
             ("warn", count("inconclusive"), "Inconclusive"), ("ok", count("not_flagged"), "Not flagged"))
    cards = "".join(f"<div class='stat {cls}'><span>{label}</span><b>{n}</b></div>" for cls, n, label in stats)
    recent = ("<section class='card'><h2>Recent cases</h2>" + _table(rows[:6], "No analyses yet.", compact=True)
              + ("<p class='small'><a href='/reports'>All cases</a></p>" if rows else "") + "</section>")
    return layout("Dashboard", (
        "<h1>Dashboard</h1><p class='lead'>Evidence analysed by this system and the result of each.</p>"
        f"<div class='stats'>{cards}</div><div class='dash'><div>{upload_card(max_bytes, allowed)}</div>"
        f"{recent}</div>"), user=user, banner=banner, active="dashboard", script=True,
        crumbs="DeepTrace / <b>Dashboard</b>")


def reports_page(user: str, banner: str, rows: list[dict], query: str) -> str:
    return layout("Cases", (
        "<h1>Cases</h1><p class='lead'>Every report on this system, newest first.</p>"
        "<form class='toolbar' method='get' action='/reports' role='search'>"
        f"<input type='search' name='q' value='{_e(query)}' placeholder='Search by case, file name or hash' "
        "aria-label='Search reports'><button class='btn'>Search</button></form>"
        f"<section class='card'>{_table(rows, 'No reports match.' if query else 'No reports yet.')}</section>"),
        user=user, banner=banner, active="reports", crumbs="DeepTrace / <b>Cases</b>")


AUDIT_LABELS = {
    "ingest": "File received and SHA-256 fingerprint recorded",
    "officer_context_recorded": "Case and statement fields recorded",
    "working_copy_created": "Working copy made; fingerprint compared with the original",
    "video_analysis": "Video analysed", "video_fallback": "Video model could not run; fallback used",
    "audio_analysis": "Audio analysed", "audio_fallback": "Audio model could not run; fallback used",
    "visuals_created": "Frame thumbnails and spectrogram made from the working copy and hashed",
    "visuals_failed": "Frame thumbnails or spectrogram could not be made",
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
        f"<div class='nav'><a href='/report/{_e(rid)}'>Back to the report</a>"
        f"<a href='/report/{_e(rid)}/audit.jsonl'>Raw audit log (JSON lines)</a></div>"
        "<h1>Chain of custody</h1><p class='lead'>Every step recorded for this file, in order. The log is "
        "append-only: each analysis of the same file adds to it.</p>"
        "<section class='card'><div class='scroll'><table class='stack'><tr class='head'><th>Time (UTC)</th><th>Event</th>"
        f"<th>Details</th></tr>{rows}</table></div></section>"), user=user, banner=banner, active="reports",
        crumbs=f"DeepTrace / Cases / <b>{_e(rid)}</b> / Audit")


def parse_audit(text: str) -> list[dict]:
    out = []
    for line in text.splitlines():
        try:
            out.append(json.loads(line))
        except json.JSONDecodeError:
            out.append({"event": "unreadable_line", "raw": line[:200]})
    return out
