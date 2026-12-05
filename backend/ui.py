"""Pages of the web service, in the same console look as the report.

Everything is server-rendered and works without JavaScript. /static/app.js adds
drag and drop, checks before upload, an upload progress bar and live analysis
steps. Every value from a user or a report is HTML-escaped. The pages keep the
service's Content-Security-Policy: inline styles only, scripts from this origin.
"""
from __future__ import annotations

import html
import json

from . import report_html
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
.live-grid{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:1.4rem;align-items:start}
.elapsed{margin:.4rem 0 0;font:600 .8rem var(--mono);color:var(--muted);text-align:right}
.facts{margin:1rem 0;padding:1rem 1.1rem;border:1px solid var(--line);border-radius:12px;background:var(--inset);
display:grid;grid-template-columns:auto minmax(0,1fr);gap:.55rem 1rem;align-items:center}
.facts .facts-title{grid-column:1/-1;font:600 .72rem var(--mono);letter-spacing:.12em;text-transform:uppercase;color:var(--accent)}
.facts dt{color:var(--muted);font-size:.86rem}.facts dd{margin:0;font-size:.92rem;overflow-wrap:anywhere}
.facts dt.new,.facts dd.new{animation:factin .45s ease-out both}
@keyframes factin{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:none}}
.sdot{display:inline-block;width:.7rem;height:.7rem;border-radius:50%;margin-right:.4rem;vertical-align:baseline}
.sdot.flag{background:var(--flag)}.sdot.warn{background:var(--warn)}.sdot.ok{background:var(--ok)}
@media (max-width:860px){.live-grid{grid-template-columns:minmax(0,1fr);gap:0}}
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
.login-split{display:grid;grid-template-columns:minmax(0,1.1fr) minmax(0,26rem);gap:4rem;align-items:center;
width:min(68rem,100%)}
.login-story .brand{font-size:1.4rem;margin-bottom:1.6rem}.login-story h2{font-size:clamp(1.6rem,3vw,2.3rem);
line-height:1.15;margin:0 0 .8rem;letter-spacing:-.02em}
.proof{list-style:none;padding:0;margin:1.4rem 0;display:grid;gap:.9rem}
.proof li{display:flex;gap:.8rem;align-items:flex-start}.proof .ico{width:1.4rem;height:1.4rem;flex:none;color:var(--accent);
margin-top:.15rem}.proof b{display:block}.proof small{color:var(--muted);font-size:.86rem}
.dash-hero{position:relative;overflow:hidden;display:flex;align-items:center;justify-content:space-between;gap:1.5rem;
margin:0 0 1rem;padding:1.5rem 1.8rem;border:1px solid var(--line);border-radius:18px;
background:radial-gradient(ellipse at 0% 0%,rgba(56,189,248,.16),transparent 60%),
radial-gradient(ellipse at 100% 100%,rgba(129,140,248,.16),transparent 55%),var(--card)}
.dash-hero h1{font-size:clamp(1.35rem,2.4vw,1.9rem);line-height:1.2;margin:.1rem 0 .4rem;letter-spacing:-.02em;max-width:34ch}
.dash-hero .lead{margin:0;max-width:62ch}.dash-hero .eyebrow{margin:0}
.eyebrow{font:600 .72rem var(--mono);letter-spacing:.14em;text-transform:uppercase;color:var(--accent)}
.hero-mark{position:relative;flex:none;width:5.5rem;height:5.5rem;opacity:.95}.hero-mark svg{width:100%;height:100%}
.hero-mark .scan{position:absolute;left:8%;right:8%;top:20%;height:2px;border-radius:2px;
background:linear-gradient(90deg,transparent,#38bdf8,transparent);box-shadow:0 0 12px #38bdf8;animation:scan 2.8s ease-in-out infinite}
@keyframes scan{0%,100%{top:22%;opacity:.2}50%{top:72%;opacity:1}}
@media (prefers-reduced-motion:reduce){.hero-mark .scan{animation:none;top:46%}}
@media (max-width:900px){.login-split{grid-template-columns:minmax(0,1fr);gap:1.6rem;justify-items:center}
.login-story{max-width:26rem}.login-story h2{font-size:1.5rem}}
@media (max-width:640px){.hero-mark{display:none}.dash-hero{padding:1.1rem 1.2rem}}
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
.side nav{flex-direction:row;flex-wrap:wrap;gap:.1rem;order:3;width:100%}.side nav a{padding:.35rem .55rem;font-size:.88rem}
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
    "compare": "<path d='M4 4h6v16H4zM14 4h6v16h-6z'/>",
    "about": "<path d='M12 22a10 10 0 1 0 0-20 10 10 0 0 0 0 20zM12 16v-5M12 8h.01'/>",
}
MARK = ("<svg viewBox='0 0 32 32' aria-hidden='true'><defs><linearGradient id='mk' x1='0' y1='0' x2='1' y2='1'>"
        "<stop offset='0' stop-color='#38bdf8'/><stop offset='1' stop-color='#818cf8'/></linearGradient></defs>"
        "<path d='M16 2l11 4.5v8.2c0 7.1-4.8 12.3-11 15.3C9.8 27 5 21.8 5 14.7V6.5z' fill='url(#mk)'/>"
        "<path d='M10.5 16.2l3.6 3.6 7.4-7.6' fill='none' stroke='#04111b' stroke-width='2.6' "
        "stroke-linecap='round' stroke-linejoin='round'/></svg>")

THEME_JS = "<script src='/static/theme.js'></script>"
# viewport-fit=cover lets the phone tab bar sit above the iPhone home indicator (see MOBILE_CSS).
VIEWPORT = "<meta name='viewport' content='width=device-width,initial-scale=1,viewport-fit=cover'>"
HEAD_META = (VIEWPORT + "<meta name='theme-color' content='#0d131a' media='(prefers-color-scheme: dark)'>"
             "<meta name='theme-color' content='#ffffff' media='(prefers-color-scheme: light)'>"
             "<meta name='apple-mobile-web-app-title' content='DeepTrace'><meta name='format-detection' "
             "content='telephone=no'>")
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
         ("audio", "Audio checked by the voice model"), ("report", "Report written"),
         ("playback", "Playable copy made for the report page"))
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
    links = (("dashboard", "/", "Dashboard", "Home", "dashboard"), ("new", "/#new", "New analysis", "New", "new"),
             ("reports", "/reports", "Cases", "Cases", "cases"), ("compare", "/compare", "Compare", "Compare", "compare"),
             ("about", "/about", "About", "About", "about"))
    current = " aria-current='page'"
    # On phones the nav becomes a tab bar along the bottom, with the short labels.
    nav = "".join(f"<a href='{href}'{current if key == active else ''}>{icon(ico)}<span class='full'>{label}</span>"
                  f"<span class='short' aria-hidden='true'>{short}</span></a>"
                  for key, href, label, short, ico in links)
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
            f"{HEAD_META}<title>{_e(title)} · DeepTrace</title>{THEME_JS}<style>{BASE_CSS}{UI_CSS}</style>{js}</head><body>"
            f"{page}</body></html>")


def login_page(banner: str, message: str = "") -> str:
    msg = f"<p class='error' role='alert'>{_e(message)}</p>" if message else ""
    return ("<!doctype html><html lang='en'><head><meta charset='utf-8'>"
            f"{HEAD_META}<title>Sign in · DeepTrace</title>"
            f"{THEME_JS}<style>{BASE_CSS}{UI_CSS}</style></head><body><span class='corner'>{TOGGLE}</span>"
            "<main id='main' class='login-wrap'><div class='login-split'><div class='login-story'>"
            f"<a class='brand' href='/about'>{MARK}<span>DeepTrace<small>Media forensics</small></span></a>"
            "<h2>Is the face real? Is the voice real? And how sure can you be?</h2>"
            "<p class='lead'>DeepTrace checks video and audio evidence for signs of AI manipulation and reports every "
            "result with its known error rate and a chain of custody.</p>" + _proof("proof") +
            "<p class='small'><a href='/about'>How it works and how often it is wrong</a></p></div>"
            f"<div class='login'>{banner}"
            "<section class='card'><h1>Sign in</h1>"
            "<p class='lead'>Synthetic media analysis for audio and video evidence.</p>" + msg +
            "<form method='post' action='/login'>"
            "<label for='u'>User name</label><input type='text' id='u' name='username' autocomplete='username' required>"
            "<label for='p'>Password</label><input type='password' id='p' name='password' "
            "autocomplete='current-password' required>"
            "<p><button class='btn'>Sign in</button></p></form></section>"
            "<p class='small center'>Every analysis is hashed and logged for chain of custody. "
            "<a href='/about'>What is DeepTrace?</a></p>"
            "</div></div></main></body></html>")


def guest_page() -> str:
    """Shown for a moment after the guest link: sets nothing itself, the response carries the cookie."""
    return ("<!doctype html><html lang='en'><head><meta charset='utf-8'>"
            f"{HEAD_META}<meta http-equiv='refresh' content='0;url=/'><title>Signing in · DeepTrace</title>"
            f"{THEME_JS}<style>{BASE_CSS}{UI_CSS}</style></head><body><main id='main' class='login-wrap'>"
            f"<div class='login center'><a class='brand' href='/'>{MARK}<span>DeepTrace<small>Media forensics</small>"
            "</span></a><p class='lead'>Signing you in as a guest…</p><p><a class='btn' href='/'>Continue</a></p>"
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
        f"<progress id='upload-bar' max='1' value='0'></progress><p class='elapsed' id='elapsed' aria-hidden='true'></p>"
        f"<div class='live-grid'><ol class='steps'>{steps}</ol>"
        "<dl class='facts' id='facts' hidden><dt class='facts-title'>Recorded so far</dt></dl></div>"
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


PROOF = (("lock", "SHA-256 on arrival", "Analysis runs on a copy whose fingerprint must match."),
         ("chart", "Known error rates", "Every result says how often the model is wrong on files like it."),
         ("log", "Chain of custody", "Every step goes into an append-only audit log."))
PROOF_ICONS = {
    "lock": "<path d='M6 11V8a6 6 0 0 1 12 0v3M5 11h14v10H5zM12 15v2'/>",
    "chart": "<path d='M4 20V10M10 20V4M16 20v-7M22 20H2'/>",
    "log": "<path d='M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01'/>",
}


def _proof(cls: str) -> str:
    return (f"<ul class='{cls}'>" + "".join(
        f"<li><svg class='ico' viewBox='0 0 24 24' aria-hidden='true'>{PROOF_ICONS[k]}</svg><span><b>{_e(t)}</b>"
        f"<small>{_e(d)}</small></span></li>" for k, t, d in PROOF) + "</ul>")


HERO = ("<section class='dash-hero'><div class='hero-copy'><p class='eyebrow'>Media forensics</p>"
        "<h1>Check video and audio evidence for AI manipulation</h1><p class='lead'>A score for the face and the voice, "
        "the error rate that comes with it, and a chain of custody for the file. Never a verdict.</p></div>"
        f"<div class='hero-mark' aria-hidden='true'>{MARK}<span class='scan'></span></div></section>")


def _clip_name(filename: str | None) -> str:
    """'03-real-face-motion-blur.mp4' -> 'Real face motion blur'."""
    stem = (filename or "").rsplit(".", 1)[0].lstrip("0123456789").lstrip("-_ ").replace("-", " ").replace("_", " ")
    return (stem[:1].upper() + stem[1:]) or (filename or "")


def demo_clips(rows: list[dict]) -> str:
    """The Showcase clips (case numbers DEMO-01 to DEMO-07), as cards a visitor can open on a phone.
    Each shows the result and score its report recorded, nothing more."""
    demo = sorted((r for r in rows if str(r.get("case") or "").upper().startswith("DEMO-")), key=lambda r: r["case"])
    if not demo:
        return ""
    seen, cards = set(), []
    for r in demo:
        if r["case"] in seen:
            continue
        seen.add(r["case"])
        label, cls = BAND_LABELS.get(r["band"], BAND_LABELS["no_score"])
        score = "" if r["score"] is None else f"{r['score']:.3f}"
        kind = "voice" if str(r.get("file") or "").lower().endswith((".wav", ".mp3", ".m4a")) else "face"
        cards.append(f"<a class='clip {cls}' href='/report/{_e(r['rid'])}'><span class='clip-top'>"
                     f"<span class='clip-id'>{_e(r['case'])}</span><span class='clip-kind'>{kind}</span></span>"
                     f"<span class='clip-name'>{_e(_clip_name(r['file']))}</span>"
                     f"<span class='clip-res'><span class='pill {cls}'>{_e(label)}</span>"
                     f"<b class='mono'>{score}</b></span></a>")
    return ("<section class='card demo'><h2>Demo clips</h2><p class='lead'>Seven clips we know the answer to, "
            "already analysed. Open one to see its full report, including the one the system gets wrong.</p>"
            f"<div class='clips'>{''.join(cards)}</div></section>")


def _guest_note(until: float) -> str:
    from datetime import datetime, timezone
    dt = datetime.fromtimestamp(until, timezone.utc)
    when = f"{dt.day} {dt:%b, %H:%M} UTC"
    return ("<p class='guest-note'><b>You are signed in as a guest</b> until " + _e(when) + ". Open a demo clip "
            "below, or analyse a short clip of your own. Please don't upload real case media or anything personal: "
            "other visitors can see the reports here and play the files.</p>")


def dashboard_page(user: str, banner: str, rows: list[dict], max_bytes: int, allowed: set[str],
                   guest_until: float | None = None) -> str:
    def count(band: str) -> int:
        return sum(1 for r in rows if r["band"] == band)
    stats = (("", len(rows), "Analyses"), ("flag", count("flagged_at_fixed_0.5"), "Flagged"),
             ("warn", count("inconclusive"), "Inconclusive"), ("ok", count("not_flagged"), "Not flagged"))
    cards = "".join(f"<div class='stat {cls}'><span>{label}</span><b>{n}</b></div>" for cls, n, label in stats)
    recent = ("<section class='card'><h2>Recent cases</h2>" + _table(rows[:6], "No analyses yet.", compact=True)
              + ("<p class='small'><a href='/reports'>All cases</a></p>" if rows else "") + "</section>")
    note = _guest_note(guest_until) if guest_until else ""
    return layout("Dashboard", (
        note + HERO +
        f"<div class='stats'>{cards}</div>{demo_clips(rows)}<div class='dash'><div>{upload_card(max_bytes, allowed)}</div>"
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
    "playback_copy_created": "Copy for playing in a browser made from the working copy and hashed",
    "playback_copy_failed": "Copy for playing in a browser could not be made",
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


COMPARE_CSS = """
.picker{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr) auto;gap:1rem;align-items:end}
.picker label{margin:0 0 .3rem}.picker .btn{justify-content:center;text-align:center}
.picker select{width:100%;font:inherit;padding:.6rem .7rem;border-radius:10px;border:1px solid var(--line-strong);
background:var(--card-2);color:var(--fg)}
.cmp{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:1rem;align-items:start}
.cmp>div{min-width:0}.cmp .card{margin:0 0 1rem}
.cmp .tag{font:600 .72rem var(--mono);letter-spacing:.12em;text-transform:uppercase;color:var(--accent);margin:0}
.cmp h2{font-size:1.05rem;margin:.25rem 0;overflow-wrap:anywhere}
.cmp-score{display:flex;gap:1.2rem;align-items:center;margin:.8rem 0 .4rem}
.cmp-score .gauge{width:118px;height:118px;flex:none}
.cmp-notes{margin:.6rem 0 0;padding-left:1.1rem;font-size:.86rem;color:var(--muted)}
.diff td:first-child{color:var(--muted);width:30%}
.about-steps{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:.8rem;margin:0;padding:0;list-style:none}
.about-steps li{background:var(--card-2);border:1px solid var(--line);border-radius:12px;padding:.9rem}
.about-steps b{display:block;font:600 .75rem var(--mono);color:var(--accent);margin-bottom:.3rem}
.bands{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:.8rem}
.bands>div{border:1px solid var(--line);border-radius:12px;padding:.9rem}
.bands p{margin:.5rem 0 0;font-size:.9rem;color:var(--muted)}
.chart{margin:.4rem 0 .6rem}
.chart .grp{font:600 .72rem var(--mono);letter-spacing:.1em;text-transform:uppercase;color:var(--muted);margin:1.1rem 0 .3rem}
.bar-r{display:grid;grid-template-columns:minmax(0,16rem) minmax(0,1fr);gap:.9rem;align-items:center;padding:.32rem 0}
.bar-r .lab{font-size:.86rem;line-height:1.3}
.track{position:relative;height:20px;margin-right:3.6rem}
.track .b{position:absolute;left:0;top:2px;bottom:2px;background:var(--accent);border-radius:0 4px 4px 0;min-width:2px}
.track .v{position:absolute;top:50%;transform:translateY(-50%);font:600 .8rem var(--mono);color:var(--fg);
white-space:nowrap;padding:0 .3rem 0 .45rem;background:var(--card);border-radius:4px}
.track .t{position:absolute;left:10%;top:-5px;bottom:-5px;border-left:1px solid var(--muted);opacity:.7}
.chart-axis{display:grid;grid-template-columns:minmax(0,16rem) minmax(0,1fr);gap:.9rem;margin-top:.2rem}
.chart-axis .ticks{position:relative;height:1.2rem;margin-right:3.6rem;border-top:1px solid var(--line)}
.chart-axis .ticks span{position:absolute;top:.2rem;transform:translateX(-50%);font:.72rem var(--mono);color:var(--muted)}
.pub{display:flex;align-items:center;gap:1rem;justify-content:space-between;margin-bottom:1.2rem}
.pub .brand{display:flex;align-items:center;gap:.6rem;font-weight:700;text-decoration:none;color:var(--fg)}
.pub .brand svg{width:2rem;height:2rem}.pub .end{display:flex;gap:.6rem;align-items:center}
@media (max-width:1000px){.about-steps{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media (max-width:860px){.cmp,.picker,.bands{grid-template-columns:minmax(0,1fr)}}
@media (max-width:640px){.bar-r,.chart-axis{grid-template-columns:minmax(0,1fr);gap:.2rem}.chart-axis>span{display:none}
.about-steps{grid-template-columns:minmax(0,1fr)}}
"""
UI_CSS += COMPARE_CSS


# Showcase polish: page-to-page fades, cards that rise in, hover states and a soft glow behind the
# content. Screen only, so printing and saved PDFs are untouched, and all movement is skipped when
# the device asks for reduced motion. Nothing here changes what a page says.
POLISH_CSS = """
@media screen{
.content{background:radial-gradient(64rem 26rem at 72% -9rem,rgba(56,189,248,.08),transparent 70%),
radial-gradient(40rem 22rem at 0% 110%,rgba(129,140,248,.05),transparent 70%)}
.side nav a{position:relative;transition:color .15s,background .15s,border-color .15s}
.side nav a[aria-current]::before{content:"";position:absolute;left:-.9rem;top:22%;bottom:22%;width:3px;
border-radius:0 3px 3px 0;background:var(--accent)}
.btn{transition:transform .15s,box-shadow .15s,filter .15s}
.btn:hover{transform:translateY(-1px);box-shadow:0 10px 24px rgba(56,189,248,.32)}.btn:active{transform:translateY(0)}
.stat,.frame,.nav a,.jump a,.btnlink,.iconbtn{transition:transform .18s,border-color .18s,box-shadow .18s,color .18s}
.stat:hover{transform:translateY(-2px);border-color:var(--line-strong)}
.js .frame:hover{transform:translateY(-2px) scale(1.02);z-index:1}
.cases tr{transition:background .15s}
.dropzone:hover .ico{transform:translateY(-3px)}.dropzone .ico{transition:transform .25s}
progress{appearance:none;-webkit-appearance:none;border:0;border-radius:99px;overflow:hidden;background:var(--line)}
progress::-webkit-progress-bar{background:var(--line)}
progress::-webkit-progress-value{background:linear-gradient(90deg,var(--accent),var(--accent-2));border-radius:99px;
transition:width .3s}
progress::-moz-progress-bar{background:var(--accent);border-radius:99px}
.steps li.active{background:linear-gradient(90deg,transparent,rgba(56,189,248,.1),transparent) no-repeat;
background-size:60% 100%;border-radius:8px}
}
@media (max-width:860px){.side nav a[aria-current]::before{display:none}}
@media screen and (prefers-reduced-motion:no-preference){
@view-transition{navigation:auto}
::view-transition-old(root),::view-transition-new(root){animation-duration:.18s}
.side{view-transition-name:dt-side}.topbar{view-transition-name:dt-top}
main>.card,main>section,main>form,main>.dash-hero,main>.hero>.card,main>.stats>.stat,main>.dash>*,main>.callout,
.login-story,.login{animation:dt-rise .5s cubic-bezier(.2,.7,.2,1) backwards}
main>:nth-child(2),main>.stats>:nth-child(2),main>.hero>:nth-child(2),main>.dash>:nth-child(2),.login{animation-delay:.07s}
main>:nth-child(3),main>.stats>:nth-child(3),main>.hero>:nth-child(3){animation-delay:.14s}
main>:nth-child(4),main>.stats>:nth-child(4){animation-delay:.21s}
main>:nth-child(n+5){animation-delay:.26s}
.frames .frame{animation:dt-rise .45s cubic-bezier(.2,.7,.2,1) backwards}
.frames .frame:nth-child(2){animation-delay:.05s}.frames .frame:nth-child(3){animation-delay:.1s}
.frames .frame:nth-child(4){animation-delay:.15s}.frames .frame:nth-child(5){animation-delay:.2s}
.frames .frame:nth-child(6){animation-delay:.25s}.frames .frame:nth-child(7){animation-delay:.3s}
.frames .frame:nth-child(n+8){animation-delay:.35s}
.live:before{animation:dt-pulse 2.4s ease-out infinite}
.steps li.active{animation:dt-sweep 1.6s linear infinite}
}
@keyframes dt-rise{from{opacity:0;transform:translateY(10px)}}
@keyframes dt-pulse{0%{box-shadow:0 0 0 0 rgba(52,211,153,.45)}70%,100%{box-shadow:0 0 0 7px rgba(52,211,153,0)}}
@keyframes dt-sweep{from{background-position:-150% 0}to{background-position:250% 0}}
"""
UI_CSS += POLISH_CSS

# Phones: the nav becomes a tab bar along the bottom (thumb reach), form fields use 16px text so
# iPhone Safari does not zoom in on focus, and nothing sits under the home indicator.
MOBILE_CSS = """
.side nav a .short{display:none}
.guest-note{margin:0 0 1rem;padding:.75rem 1rem;border-radius:12px;border:1px solid rgba(56,189,248,.35);
background:rgba(56,189,248,.08);font-size:.9rem}
.demo .clips{display:grid;grid-template-columns:repeat(auto-fill,minmax(13.5rem,1fr));gap:.75rem;margin-top:.4rem}
.clip{display:flex;flex-direction:column;gap:.45rem;padding:.85rem .95rem;border:1px solid var(--line);border-radius:12px;
background:var(--card-2);color:var(--fg);text-decoration:none;border-left:3px solid var(--line-strong);min-width:0}
.clip.flag{border-left-color:var(--flag)}.clip.ok{border-left-color:var(--ok)}.clip.warn{border-left-color:var(--warn)}
.clip:hover{border-color:var(--accent)}
.clip-top{display:flex;justify-content:space-between;font:600 .7rem var(--mono);letter-spacing:.08em;color:var(--muted)}
.clip-kind{text-transform:uppercase}
.clip-name{font-weight:600;line-height:1.3}
.clip-res{display:flex;justify-content:space-between;align-items:center;gap:.5rem}
.clip-res b{font-size:.9rem}
.clip-res .pill{white-space:nowrap}
@media screen{.clip{transition:transform .18s,border-color .18s}.clip:hover{transform:translateY(-2px)}}
@media (max-width:860px){
.side{view-transition-name:none}
.side nav{position:fixed;left:0;right:0;bottom:0;z-index:30;order:0;width:auto;display:grid;
grid-template-columns:repeat(5,minmax(0,1fr));gap:.15rem;padding:.35rem .4rem calc(.35rem + env(safe-area-inset-bottom));
background:var(--panel);border-top:1px solid var(--line);box-shadow:0 -8px 24px rgba(0,0,0,.18)}
.side nav a{flex-direction:column;justify-content:center;gap:.18rem;padding:.4rem .1rem;font-size:.68rem;font-weight:600;
text-align:center;border-radius:10px;min-height:3rem}
.side nav a .ico{width:1.35rem;height:1.35rem}
.side nav a .full{display:none}.side nav a .short{display:inline}
.side nav a[aria-current]{background:rgba(56,189,248,.12);border-color:transparent;color:var(--accent)}
main{padding-bottom:calc(6rem + env(safe-area-inset-bottom))}
.side{padding-top:calc(.55rem + env(safe-area-inset-top))}
input[type=text],input[type=password],input[type=date],input[type=search],textarea,select{font-size:16px}
.btn{min-height:2.75rem}
.demo .clips{grid-template-columns:repeat(auto-fill,minmax(10rem,1fr))}
}
@media (max-width:420px){.demo .clips{grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:.55rem}
.clip{padding:.7rem .75rem}.clip-name{font-size:.9rem}
.clip-res{flex-direction:column;align-items:flex-start;gap:.35rem}.clip-res .pill{font-size:.7rem;padding-inline:.5rem}}
@media print{.demo,.guest-note{display:none}}
"""
UI_CSS += MOBILE_CSS


def _option(r: dict, picked: str) -> str:
    label, _ = BAND_LABELS.get(r["band"], BAND_LABELS["no_score"])
    score = "" if r["score"] is None else f" {r['score']:.3f}"
    sel = " selected" if r["rid"] == picked else ""
    return f"<option value='{_e(r['rid'])}'{sel}>{_e(r['case'])} · {_e(r['file'])} · {_e(label)}{score}</option>"


def _picker(rows: list[dict], picked: list[str]) -> str:
    first, second = (picked + ["", ""])[:2]
    pick = lambda name, chosen: (f"<div><label for='{name}'>{'First' if name == 'r1' else 'Second'} report</label>"  # noqa: E731
                                 f"<select id='{name}' name='r'><option value=''>Choose a report</option>"
                                 + "".join(_option(r, chosen) for r in rows) + "</select></div>")
    return ("<form class='card picker' method='get' action='/compare'>" + pick("r1", first) + pick("r2", second)
            + "<button class='btn'>Compare</button></form>")


def _side(rep: dict, rid: str, tag: str) -> str:
    conf, f = rep["confidence"], rep["file"]
    label, cls = BAND_LABELS.get(conf.get("decision_band"), BAND_LABELS["no_score"])
    score = conf.get("overall_score")
    media = f.get("media") or {}
    kinds = " and ".join(k for k, on in (("video", media.get("has_video")), ("audio", media.get("has_audio"))) if on)
    case = ((rep.get("examination") or {}).get("5.1_general") or {}).get("case_identifier")
    gauge = report_html._gauge(score, cls) if score is not None else ""
    # The report's warnings, minus its pointer to tables this page does not show.
    notes = (report_html._independent_note(rep) + report_html._field_conditions_note(rep)
             + report_html._audio_field_note(rep)).replace(" See the known error rates below.", "")
    # The report page gives these panels ids for its section bar; two on one page would clash.
    visual = (report_html._frames(rep, rid) + report_html._audio_panel(rep, rid)).replace(
        " id='frames'", "").replace(" id='audio'", "")
    return (f"<div><section class='card'><p class='tag'>{_e(tag)}</p>"
            f"<h2><a href='/report/{_e(rid)}'>{_e(f.get('filename'))}</a></h2>"
            f"<p class='small'>{('Case ' + _e(case) + ' · ') if isinstance(case, str) else ''}{_e(kinds or 'no stream')}"
            + (f", {media['duration_seconds']:.1f} s" if media.get("duration_seconds") else "") + "</p>"
            f"<div class='cmp-score'>{gauge}<div><span class='pill {cls}'>{_e(label)}</span>"
            f"{report_html._basis(rep)}</div></div>"
            + (f"<ul class='cmp-notes'>{notes}</ul>" if notes else "") + f"</section>{visual}</div>")


def _diff(a: dict, b: dict) -> str:
    def val(rep, key):
        conf, f = rep["confidence"], rep["file"]
        if key == "result":
            return BAND_LABELS.get(conf.get("decision_band"), BAND_LABELS["no_score"])[0]
        if key == "score":
            s = conf.get("overall_score")
            return "no score" if s is None else f"{s:.3f}"
        if key == "basis":
            return ", ".join(conf.get("headline_modules") or []) or "none"
        return f.get("sha256", "")[:16] + "…"
    sa, sb = a["confidence"].get("overall_score"), b["confidence"].get("overall_score")
    change = f" ({sb - sa:+.3f})" if sa is not None and sb is not None else ""
    same = a["file"].get("sha256") == b["file"].get("sha256")
    rows = [("Result", val(a, "result"), val(b, "result")), ("Score", val(a, "score"), val(b, "score") + change),
            ("Set by", val(a, "basis"), val(b, "basis")),
            ("SHA-256", val(a, "sha"), val(b, "sha") + (" (same file)" if same else ""))]
    return ("<section class='card'><h3>What changed</h3><div class='scroll'><table class='diff'><tr><th></th>"
            "<th>First</th><th>Second</th></tr>" + "".join(
                f"<tr><td>{_e(k)}</td><td class='mono'>{_e(x)}</td><td class='mono'>{_e(y)}</td></tr>"
                for k, x, y in rows) + "</table></div></section>")


def compare_page(user: str, banner: str, rows: list[dict], picked: list[str], reports: list[dict] | None) -> str:
    """Two reports side by side, e.g. a clip and a degraded copy of it."""
    body = ("<h1>Compare</h1><p class='lead'>Two reports side by side, for example a clip and a compressed or "
            "blurred copy of it. Each keeps its own known error rates and chain of custody.</p>" + _picker(rows, picked))
    if reports:
        (a, b), (ra, rb) = reports, picked
        body += (_diff(a, b) + "<div class='cmp'>" + _side(a, ra, "First") + _side(b, rb, "Second") + "</div>")
    elif len(rows) < 2:
        body += "<p class='empty'>Analyse at least two files to compare them.</p>"
    return layout("Compare", body, user=user, banner=banner, active="compare", crumbs="DeepTrace / <b>Compare</b>")


# The rates shown on the About page: label, where it sits in the summary, and the condition.
ABOUT_RATES = (
    ("built", "Face · FaceForensics++ c23", ("in_distribution_test_sets_fixed_0_5",), "FF++ c23", None),
    ("built", "Face · DFD actor split", ("in_distribution_test_sets_fixed_0_5",), "DFD actor split", None),
    ("built", "Face · RTFS-10k test", ("in_distribution_test_sets_fixed_0_5",), "RTFS-10k test", None),
    ("away", "Voice v2.1 · phone and VoIP codecs (ASVspoof 2021 LA)", ("audio_test_sets_fixed_0_5",),
     "ASVspoof 2021 LA", None),
    ("away", "Voice v2.1 · other corpora and codecs (ASVspoof 2021 DF)", ("audio_test_sets_fixed_0_5",),
     "ASVspoof 2021 DF", None),
    ("away", "Face · RTFS-10k at 360p, heavy compression",
     ("post_freeze", "video_robustness_fixed_0_5"), "RTFS-10k test", "360p, H.264 CRF 38"),
    ("away", "Face · Celeb-DF v2, a source it never saw", ("independent_test_sets_fixed_0_5",), "Celeb-DF v2", None),
)


def _rate(summary: dict, path: tuple, prefix: str, cond: str | None) -> dict | None:
    section = summary
    for key in path:
        section = (section or {}).get(key) or {}
    for label, m in section.items():
        if label.startswith(prefix):
            m = m.get(cond) if cond else m
            return m if isinstance(m, dict) and m.get("fpr") is not None else None
    return None


def _pct(x: float) -> str:
    return f"{100 * x:.1f}%" if x < 0.1 else f"{100 * x:.0f}%"


def _rates_chart(summary: dict) -> str:
    rows = {"built": [], "away": []}
    for group, label, path, prefix, cond in ABOUT_RATES:
        m = _rate(summary, path, prefix, cond)
        if m:
            rows[group].append((label, m))
    if not any(rows.values()):
        return "<p class='empty'>No measured error rates are bundled with this build.</p>"
    titles = {"built": "On the data it was built for", "away": "Away from it, on harder files tested later"}
    bars, table = [], []
    for group in ("built", "away"):
        if rows[group]:
            bars.append(f"<p class='grp'>{titles[group]}</p>")
        for label, m in sorted(rows[group], key=lambda x: x[1]["fpr"]):
            fpr, ci = m["fpr"], m.get("fpr_ci95") or [None, None]
            ci_text = f"95% CI {_pct(ci[0])} to {_pct(ci[1])}" if None not in ci else ""
            tip = f"{label}: {_pct(fpr)} of real files wrongly flagged" + (f" ({ci_text})" if ci_text else "")
            bars.append(f"<div class='bar-r' title='{_e(tip)}'><span class='lab'>{_e(label)}</span>"
                        f"<span class='track'><span class='t' aria-hidden='true'></span>"
                        f"<span class='b' style='width:{100 * fpr:.1f}%'></span>"
                        f"<span class='v' style='left:{100 * fpr:.1f}%'>{_pct(fpr)}</span></span></div>")
            table.append(f"<tr><td>{_e(label)}</td><td class='mono'>{_pct(fpr)}</td><td class='mono'>{_e(ci_text)}</td></tr>")
    ticks = "".join(f"<span style='left:{x}%'>{lab}</span>" for x, lab in ((0, "0%"), (10, "10% target"),
                                                                           (50, "50%"), (100, "100%")))
    return ("<div class='chart' role='img' aria-label='False-positive rate by test set; the table below has the "
            f"figures'>{''.join(bars)}<div class='chart-axis' aria-hidden='true'><span></span>"
            f"<span class='ticks'>{ticks}</span></div></div>"
            "<details class='section'><summary>Show as a table</summary><div class='scroll'><table><tr>"
            "<th>Test set</th><th>Real files wrongly flagged</th><th>Confidence interval</th></tr>"
            + "".join(table) + "</table></div></details>")


def about_page(user: str | None, banner: str, summary: dict) -> str:
    """What DeepTrace is, for judges and visitors. Open without signing in."""
    steps = (("Upload", "A video or audio file, with its case number."),
             ("Fingerprint", "SHA-256 of the file on arrival, recorded in an append-only audit log."),
             ("Working copy", "Analysis runs on a copy whose fingerprint must match the original."),
             ("Two trained models", "One looks at faces in 8 frames, one listens to 4-second windows of speech."),
             ("Report", "A score with its known error rate, plain-language warnings and the chain of custody."))
    bands = (("flag", "Flagged", "The trained model scored 0.5 or above: signs it associates with synthetic media."),
             ("warn", "Inconclusive", "Between the validation line and 0.5. A reason to look closer, nothing more."),
             ("ok", "Not flagged", "Under the line. This does not show that the file is authentic."))
    head = "" if user else (
        "<header class='pub'><a class='brand' href='/about'>" + MARK + "<span>DeepTrace</span></a>"
        f"<span class='end'>{TOGGLE}<a class='btn' href='/'>Sign in</a></span></header>")
    body = (head + "<h1>About DeepTrace</h1><p class='lead'>DeepTrace checks video and audio evidence for signs that "
            "a face or a voice was made or changed by AI. It reports a score, the error rate that comes with that "
            "score, and a chain of custody for the file. It never gives a verdict.</p>"
            "<section class='card'><h2>How it works</h2><ol class='about-steps'>"
            + "".join(f"<li><b>{i}. {_e(t)}</b>{_e(d)}</li>" for i, (t, d) in enumerate(steps, 1)) + "</ol></section>"
            "<section class='card'><h2>Reading a result</h2><div class='bands'>"
            + "".join(f"<div><span class='pill {c}'>{_e(t)}</span><p>{_e(d)}</p></div>" for c, t, d in bands)
            + "</div><p class='small'>The score is not a probability that the file is fake.</p></section>"
            "<section class='card'><h2>How often it is wrong</h2><p class='lead'>Share of <b>real</b> files the system "
            "wrongly flags, at its fixed 0.5 cut-off. Lower is better; the project's target was under 10%.</p>"
            + _rates_chart(summary) +
            "<p class='small'>On the data it was trained for, it meets the target. On footage and recordings unlike "
            "its training data it does not, which is why every report says which situation applies. How many "
            "fakes it misses is in every report too.</p></section>"
            "<section class='card'><h2>What it does not claim</h2><ul>"
            "<li>That a file is authentic or fake. Reports give observations and scores, not verdicts.</li>"
            "<li>That a score is a probability.</li>"
            "<li>That it is validated for forensic use. Reports are unsigned until a qualified examiner reviews "
            "and signs them.</li></ul></section>"
            "<section class='card'><h2>Data</h2><p class='small'>Video: FaceForensics++, DFD, RTFS-10k, SDFVD and "
            "Celeb-DF v2. Audio: ASVspoof 2019 LA, ASVspoof 2021 LA and DF, In-the-Wild and LibriSpeech. Each set's terms "
            "are recorded in the evaluation protocols; no DPS media was used.</p></section>"
            "<p class='small'>Built by the Synthetic Media Intercept team at the Mississippi AI Innovation Hub for "
            "the Mississippi Department of Public Safety.</p>")
    return layout("About", body, user=user, banner=banner, active="about",
                  crumbs="DeepTrace / <b>About</b>")
