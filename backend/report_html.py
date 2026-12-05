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
import json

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
    "logistic_head_v21": "Trained model (voice v2.1), logistic head fitted on ASVspoof 2019 LA and In-the-Wild "
                         "training speakers with degraded copies",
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
ANOMALY_TEXT = {"model_flags_face_as_synthetic": "face model: signs of a synthetic face",
                "model_flags_voice_as_synthetic": "voice model: signs of synthetic speech"}

CSS = """
:root{--bg:#0a0e13;--panel:#0d131a;--card:#121a24;--card-2:#17212d;--fg:#e6edf3;--muted:#8a97a8;--line:#1f2b38;
--accent:#38bdf8;--accent-2:#818cf8;--ok:#34d399;--ok-bg:rgba(52,211,153,.12);--warn:#fbbf24;--warn-bg:rgba(251,191,36,.12);
--flag:#f87171;--flag-bg:rgba(248,113,113,.13);--np:#fbbf24;--np-bg:rgba(251,191,36,.12);
--mono:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;--line-strong:#2c3b4c;--code:#a5d8f5;--lane:rgba(255,255,255,.02);--inset:rgba(0,0,0,.12);--topbar:rgba(13,19,26,.7);--shadow:0 1px 0 rgba(255,255,255,.03) inset,0 8px 24px rgba(0,0,0,.25);color-scheme:dark}
:root[data-theme=light]{--bg:#f3f5f8;--panel:#ffffff;--card:#ffffff;--card-2:#fbfcfe;--fg:#0f1720;--muted:#566273;--line:#dde3ea;--line-strong:#c3cdd9;--accent:#0284c7;--accent-2:#4f46e5;--ok:#047857;--ok-bg:#d1fae5;--warn:#a16207;--warn-bg:#fef3c7;--flag:#b91c1c;--flag-bg:#fee2e2;--np:#a16207;--np-bg:#fef3c7;--code:#0369a1;--lane:#f3f5f8;--inset:#f7f9fb;--topbar:rgba(255,255,255,.82);--shadow:0 1px 2px rgba(16,24,40,.06),0 6px 16px rgba(16,24,40,.06);color-scheme:light}
@media (prefers-color-scheme:light){:root:not([data-theme=dark]){--bg:#f3f5f8;--panel:#ffffff;--card:#ffffff;--card-2:#fbfcfe;--fg:#0f1720;--muted:#566273;--line:#dde3ea;--line-strong:#c3cdd9;--accent:#0284c7;--accent-2:#4f46e5;--ok:#047857;--ok-bg:#d1fae5;--warn:#a16207;--warn-bg:#fef3c7;--flag:#b91c1c;--flag-bg:#fee2e2;--np:#a16207;--np-bg:#fef3c7;--code:#0369a1;--lane:#f3f5f8;--inset:#f7f9fb;--topbar:rgba(255,255,255,.82);--shadow:0 1px 2px rgba(16,24,40,.06),0 6px 16px rgba(16,24,40,.06);color-scheme:light}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.55 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
-webkit-font-smoothing:antialiased}
main{max-width:76rem;margin:0 auto;padding:1.5rem 1.5rem 3rem}
a{color:var(--accent)}
h1{font-size:1.55rem;margin:.2rem 0;letter-spacing:-.01em}
h2{font-size:1.1rem;margin:0 0 .8rem;letter-spacing:-.005em}
h3{font-size:.95rem;margin:1.2rem 0 .6rem;color:var(--fg)}
.card{background:linear-gradient(180deg,var(--card-2),var(--card));border:1px solid var(--line);border-radius:14px;
padding:1.15rem 1.3rem;margin:1rem 0;box-shadow:var(--shadow)}
.card>h3:first-child,.card>h2:first-child{margin-top:0}
.meta,.small{color:var(--muted);font-size:.84rem}
.nav{display:flex;flex-wrap:wrap;gap:.5rem;font-size:.88rem;margin-bottom:.8rem;align-items:center}
.nav a{border:1px solid var(--line);border-radius:8px;padding:.3rem .7rem;text-decoration:none;background:var(--card)}
.nav a:hover{border-color:var(--accent)}
.tier{font:600 .72rem/1 var(--mono);letter-spacing:.12em;text-transform:uppercase;color:var(--accent);margin:1.6rem 0 .3rem}
.pill{display:inline-block;padding:.12rem .6rem;border-radius:999px;font-size:.78rem;font-weight:650;border:1px solid transparent}
.pill.ok{color:var(--ok);background:var(--ok-bg);border-color:rgba(52,211,153,.3)}
.pill.warn{color:var(--warn);background:var(--warn-bg);border-color:rgba(251,191,36,.3)}
.pill.flag{color:var(--flag);background:var(--flag-bg);border-color:rgba(248,113,113,.35)}
.pill.muted{color:var(--muted);background:var(--card);border-color:var(--line)}
.verdict{display:flex;flex-wrap:wrap;align-items:center;gap:.6rem 1.2rem}
.verdict .band,.band{font-size:1.5rem;font-weight:800;padding:.2rem .85rem;border-radius:10px;letter-spacing:.01em}
.band.ok{color:var(--ok);background:var(--ok-bg)}.band.warn{color:var(--warn);background:var(--warn-bg)}
.band.flag{color:var(--flag);background:var(--flag-bg)}.band.muted{color:var(--muted);background:var(--card)}
.score{font-size:1.05rem;color:var(--muted)}.score b{color:var(--fg);font-family:var(--mono)}
.meter{position:relative;height:10px;border-radius:6px;margin:1.7rem 0 1.9rem;
background:linear-gradient(90deg,rgba(52,211,153,.35),rgba(251,191,36,.35),rgba(248,113,113,.45));border:1px solid var(--line)}
.meter .dot{position:absolute;top:50%;width:18px;height:18px;margin:-9px 0 0 -9px;border-radius:50%;
background:var(--fg);border:3px solid var(--card);box-shadow:0 0 0 3px rgba(56,189,248,.35)}
.meter .tick{position:absolute;top:-6px;bottom:-6px;width:2px;background:var(--muted)}
.meter .tick span{position:absolute;top:-1.35rem;left:50%;transform:translateX(-50%);white-space:nowrap;
font:.7rem var(--mono);color:var(--muted)}
.meter .tick.below span{top:auto;bottom:-1.35rem}
.callout{border:1px solid rgba(251,191,36,.35);border-left:4px solid var(--warn);background:var(--warn-bg);
padding:.65rem .95rem;border-radius:10px;margin:.8rem 0}
.callout.info{border-color:rgba(56,189,248,.35);border-left-color:var(--accent);background:rgba(56,189,248,.08)}
ul{margin:.3rem 0;padding-left:1.2rem}li{margin:.2rem 0}
table{width:100%;border-collapse:collapse;font-size:.88rem}
th,td{text-align:left;padding:.5rem .6rem;border-bottom:1px solid var(--line);vertical-align:top}
th{color:var(--muted);font-weight:600;font-size:.75rem;text-transform:uppercase;letter-spacing:.06em}
tr:hover td{background:rgba(56,189,248,.04)}
.scroll{overflow-x:auto}
dl{display:grid;grid-template-columns:minmax(8rem,14rem) 1fr;gap:.35rem 1rem;margin:0}
dt{color:var(--muted);font-size:.86rem}dd{margin:0;overflow-wrap:anywhere}
code,.hash{font-family:var(--mono);font-size:.8rem;overflow-wrap:anywhere;color:var(--code)}
.copy{margin-left:.4rem;font:.7rem var(--mono);padding:.05rem .45rem;border-radius:6px;border:1px solid var(--line);background:var(--card);color:var(--muted);cursor:pointer;vertical-align:middle}.copy:hover{color:var(--accent);border-color:var(--accent)}
.btnlink{font:inherit;font-size:.88rem;border:1px solid var(--line);border-radius:8px;padding:.3rem .7rem;background:var(--card);color:var(--accent);cursor:pointer}.btnlink:hover{border-color:var(--accent)}
.js .js-hide{display:none}
.np{color:var(--np);background:var(--np-bg);padding:0 .35rem;border-radius:4px;font-size:.8rem}
.pass{color:var(--ok);font-weight:650}.miss{color:var(--flag);font-weight:650}
.status{font:700 .78rem var(--mono);letter-spacing:.06em;color:var(--flag);text-transform:uppercase}
footer{margin-top:2rem;font-size:.78rem;color:var(--muted)}
.timeline,.wave{width:100%;height:auto;display:block;margin:.4rem 0}
.tl-lane{fill:var(--lane);stroke:var(--line)}.tl-label{fill:var(--muted);font:12px var(--mono)}
.tl-ok{fill:var(--ok)}.tl-warn{fill:var(--warn)}.tl-flag{fill:var(--flag)}
.key{display:inline-block;width:.8rem;height:.8rem;border-radius:3px;vertical-align:middle;margin:0 .2rem 0 .6rem}
.key.tl-ok{background:var(--ok)}.key.tl-warn{background:var(--warn)}.key.tl-flag{background:var(--flag)}
.hero{display:grid;grid-template-columns:minmax(15rem,1fr) minmax(15rem,1.1fr) minmax(15rem,1.2fr);gap:1rem;margin:1rem 0}
.hero .card{margin:0;min-width:0}
.hero dl{grid-template-columns:1fr;gap:.1rem}.hero dt{margin-top:.5rem}
.verdict-card{display:flex;flex-direction:column;align-items:center;text-align:center;gap:.5rem}
.gauge{width:170px;height:170px;display:block}
.g-track{fill:none;stroke:var(--line);stroke-width:11}
.g-val{fill:none;stroke-width:11;stroke-linecap:round;stroke-dasharray:339.3;stroke-dashoffset:var(--off);
animation:gfill 1.3s cubic-bezier(.2,.8,.2,1);filter:drop-shadow(0 0 6px currentColor)}
.gauge.ok .g-val{stroke:var(--ok);color:var(--ok)}.gauge.warn .g-val{stroke:var(--warn);color:var(--warn)}
.gauge.flag .g-val{stroke:var(--flag);color:var(--flag)}.gauge.muted .g-val{stroke:var(--muted)}
.g-num{fill:var(--fg);font:700 26px var(--mono);text-anchor:middle}.g-cap{fill:var(--muted);font:11px var(--mono);text-anchor:middle}
@keyframes gfill{from{stroke-dashoffset:339.3}}
.bars{display:grid;gap:.85rem}
.bar-row .bar-top{display:flex;justify-content:space-between;gap:.75rem;font-size:.86rem;margin-bottom:.3rem}
.bar-row .bar-top b{font-family:var(--mono);flex:none}
.bar{height:8px;border-radius:6px;background:var(--line);overflow:hidden}
.bar i{display:block;height:100%;border-radius:6px;width:var(--w);animation:grow 1.1s cubic-bezier(.2,.8,.2,1)}
.bar i.ok{background:var(--ok)}.bar i.warn{background:var(--warn)}.bar i.flag{background:var(--flag)}
@keyframes grow{from{width:0}}
.frames{display:grid;grid-template-columns:repeat(auto-fill,minmax(8.5rem,1fr));gap:.7rem}
.frame{margin:0;border:2px solid var(--line);border-radius:10px;overflow:hidden;background:#000;position:relative}
.frame img{display:block;width:100%;aspect-ratio:16/9;object-fit:cover}
.frame figcaption{display:flex;justify-content:space-between;padding:.3rem .5rem;font:.75rem var(--mono);
background:var(--card);color:var(--muted)}
.frame.flag{border-color:var(--flag);box-shadow:0 0 0 1px var(--flag),0 0 18px rgba(248,113,113,.25)}
.frame.flag figcaption b{color:var(--flag)}.frame.warn{border-color:var(--warn)}.frame.warn figcaption b{color:var(--warn)}
.frame.ok figcaption b{color:var(--ok)}
.wave-env{fill:url(#wavegrad);opacity:.9}.wave-mid{stroke:var(--line)}
.wave-win{opacity:.22}.wave-win.flag{fill:var(--flag);opacity:.35}.wave-win.warn{fill:var(--warn);opacity:.25}.wave-win.ok{fill:none}
.spectro{display:block;width:100%;height:9rem;border-radius:8px;border:1px solid var(--line);image-rendering:auto;
object-fit:fill;margin-top:.5rem;background:#0b0f14}
.axis{display:flex;justify-content:space-between;font:.72rem var(--mono);color:var(--muted);margin-top:.2rem}
.chips{display:flex;flex-wrap:wrap;gap:.4rem;margin:.4rem 0 .2rem}
.chip{font:.74rem var(--mono);padding:.15rem .55rem;border-radius:6px;border:1px solid var(--line);color:var(--muted);background:var(--card)}
@media (max-width:1000px){.hero{grid-template-columns:minmax(0,1fr)}}
@media (max-width:600px){dl{grid-template-columns:1fr}dt{margin-top:.4rem}main{padding:1rem}h1{font-size:1.2rem}}
@media (prefers-reduced-motion:reduce){.g-val,.bar i{animation:none}}
td.nw{white-space:nowrap}
.js .frame{cursor:zoom-in}.frame:focus-visible{outline:3px solid var(--accent);outline-offset:2px}
.frame.hl{outline:3px solid var(--accent);outline-offset:2px;transform:translateY(-2px)}
.timeline rect.tl-hl{stroke:var(--fg);stroke-width:2.5}
.scrub{position:relative;cursor:crosshair}.scrub .ph{position:absolute;top:0;bottom:0;width:2px;margin-left:-1px;
background:var(--fg);opacity:.85;pointer-events:none;box-shadow:0 0 6px rgba(0,0,0,.4)}
.scrub-read{min-height:1.3em;margin:.35rem 0 0;font-family:var(--mono)}
.player{position:relative;overflow:hidden}
.player::before{content:"";position:absolute;inset:-40% -10% auto;height:70%;pointer-events:none;
background:radial-gradient(closest-side,rgba(56,189,248,.10),transparent);filter:blur(10px)}
.pl-head-row{position:relative;display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:.5rem 1rem;margin-bottom:.7rem}
.pl-head-row h3{margin:0}
.pl-now{display:flex;flex-wrap:wrap;align-items:center;gap:.4rem;font-family:var(--mono)}
.pl-now[hidden]{display:none}
.pl-t{font-size:.85rem;color:var(--muted);min-width:4.2rem}
.pl-chip{display:inline-flex;align-items:baseline;gap:.45rem;padding:.25rem .65rem;border-radius:999px;border:1px solid var(--line);
background:var(--card);font-size:.78rem;color:var(--muted);transition:border-color .2s,background .2s,color .2s}
.pl-chip b{font-size:.95rem;color:var(--fg);font-variant-numeric:tabular-nums}
.pl-chip.ok{border-color:rgba(52,211,153,.45);background:var(--ok-bg)}.pl-chip.ok b{color:var(--ok)}
.pl-chip.warn{border-color:rgba(251,191,36,.45);background:var(--warn-bg)}.pl-chip.warn b{color:var(--warn)}
.pl-chip.flag{border-color:rgba(248,113,113,.5);background:var(--flag-bg)}.pl-chip.flag b{color:var(--flag)}
.pl-stage{position:relative;border-radius:12px;overflow:hidden;border:1px solid var(--line)}
.pl-stage.video{background:#000}
.pl-stage.video video{display:block;width:100%;max-height:min(62vh,540px);background:#000}
.pl-stage.audio{padding:.6rem;background:var(--inset,var(--card))}.pl-stage.audio audio{display:block;width:100%}
.pl-track{position:relative;margin-top:.8rem;display:grid;gap:.35rem}
.pl-lane{display:grid;grid-template-columns:3.6rem minmax(0,1fr);align-items:center;gap:.6rem}
.pl-name{font:600 .72rem var(--mono);letter-spacing:.06em;text-transform:uppercase;color:var(--muted)}
.pl-bar{position:relative;height:1.9rem;border-radius:8px;background:var(--lane,rgba(255,255,255,.04));
border:1px solid var(--line);overflow:hidden;cursor:pointer;touch-action:manipulation}
.pl-bar i{position:absolute;top:4px;bottom:4px;min-width:4px;border-radius:4px;opacity:.75;transition:opacity .15s,transform .15s}
.pl-bar i+i{box-shadow:-2px 0 0 var(--card)}
.pl-bar i.ok{background:var(--ok)}.pl-bar i.warn{background:var(--warn)}.pl-bar i.flag{background:var(--flag)}
.pl-bar i:hover,.pl-bar i.on{opacity:1}.pl-bar i.on{transform:scaleY(1.12);box-shadow:0 0 0 2px var(--fg)}
.pl-ph{position:absolute;top:0;bottom:0;width:2px;margin-left:-1px;background:var(--fg);pointer-events:none;
box-shadow:0 0 0 1px rgba(0,0,0,.25),0 0 10px rgba(56,189,248,.8)}
.pl-axis{display:flex;justify-content:space-between;margin-left:4.2rem;font:.72rem var(--mono);color:var(--muted)}
.tl-wrap{position:relative}.tl-wrap .ph{position:absolute;top:0;bottom:18px;width:2px;margin-left:-1px;background:var(--fg);
opacity:.85;pointer-events:none;box-shadow:0 0 8px rgba(56,189,248,.7)}
.lb-btn.lb-play{width:auto;height:auto;font-size:.9rem;line-height:1.2}
.lb-play{position:absolute;bottom:1.1rem;left:50%;transform:translateX(-50%);border-radius:999px;border:1px solid rgba(255,255,255,.3);
background:#38bdf8;color:#04121c;border-color:#38bdf8;padding:.6rem 1.2rem;font:650 .92rem inherit;cursor:pointer;box-shadow:0 6px 24px rgba(56,189,248,.35)}.lb-play:hover{background:#7dd3fc}
@media (max-width:640px){.pl-lane{grid-template-columns:3rem minmax(0,1fr);gap:.45rem}.pl-axis{margin-left:3.45rem}
.pl-bar{height:2.2rem}.pl-head-row{flex-direction:column;align-items:flex-start}.pl-stage.video video{max-height:48vh}}
@media (prefers-reduced-motion:reduce){.pl-bar i,.pl-chip{transition:none}}
.lb{position:fixed;inset:0;z-index:100;display:flex;align-items:center;justify-content:center;gap:.6rem;padding:1rem;
background:rgba(4,9,14,.88);backdrop-filter:blur(4px)}.lb[hidden]{display:none}
.lb figure{margin:0;max-width:min(980px,100%);border:3px solid var(--line);border-radius:14px;overflow:hidden;background:#000}
.lb figure.flag{border-color:var(--flag)}.lb figure.warn{border-color:var(--warn)}.lb figure.ok{border-color:var(--ok)}
.lb img{display:block;width:100%;max-height:78vh;object-fit:contain}
.lb figcaption{display:flex;justify-content:space-between;gap:1rem;padding:.6rem .9rem;font:.9rem var(--mono);color:#e6edf3;background:#0d131a}
.lb-btn{flex:none;width:2.8rem;height:2.8rem;border-radius:50%;border:1px solid rgba(255,255,255,.25);background:rgba(13,19,26,.8);
color:#fff;font-size:1.6rem;line-height:1;cursor:pointer}.lb-btn:hover{border-color:#38bdf8}
.lb-close{position:absolute;top:1rem;right:1rem}body.lb-open{overflow:hidden}
@media (max-width:640px){.lb{flex-wrap:wrap}.lb-prev,.lb-next{order:2}}
.jump{display:flex;gap:.4rem;flex-wrap:wrap;margin:.2rem 0 1.2rem}
.jump a{font-size:.8rem;padding:.3rem .7rem;border:1px solid var(--line);border-radius:999px;color:var(--muted);
text-decoration:none;background:var(--card)}.jump a:hover{color:var(--accent);border-color:var(--accent)}
[id]{scroll-margin-top:4.5rem}
details.fold{border:1px solid var(--line);border-radius:12px;padding:0 1rem;margin:1.2rem 0;background:var(--inset)}
details.fold>summary{cursor:pointer;list-style:none;padding:.85rem 0 .85rem 1.4rem;position:relative}
details.fold>summary::-webkit-details-marker{display:none}
details.fold>summary::before{content:'';position:absolute;left:.15rem;top:1.3rem;width:.45rem;height:.45rem;
border-right:2px solid var(--accent);border-bottom:2px solid var(--accent);transform:rotate(-45deg);transition:transform .15s}
details.fold[open]>summary::before{transform:rotate(45deg);top:1.15rem}
details.fold>summary h3{display:inline;margin:0}details.fold>summary .small{display:block;margin-top:.15rem}
details.fold[open]>summary{border-bottom:1px solid var(--line);margin-bottom:.4rem}
@media print{details.fold{border:0;padding:0;background:none}details.fold>summary::before{display:none}
details.fold>summary{padding-left:0}}
.print-only{display:none}
.meaning .trust{margin:.2rem 0 .55rem;font-size:1.02rem;line-height:1.5}
.meaning .small{margin:.2rem 0 0}
table.rates td.pass{color:var(--ok);font-weight:650}table.rates td.miss{color:var(--flag);font-weight:650}
table.rates td.na{color:var(--muted)}table.rates td small{display:block;font-weight:400;color:var(--muted)}
table.rates tr.grp td{padding-top:.9rem;font:600 .72rem var(--mono);letter-spacing:.06em;text-transform:uppercase;
color:var(--muted);border-bottom:1px solid var(--line)}
details.fold.sub{margin:.8rem 0 1rem;background:none}
@media screen and (max-width:640px){table.rates tr:first-child{display:none}
table.rates tr{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:0 .5rem;padding:.45rem 0;border-bottom:1px solid var(--line)}
table.rates td{border:0;padding:.1rem 0}table.rates td:first-child,table.rates tr.grp td{grid-column:1/-1}
table.rates td:first-child{font-weight:600}
table.rates td[data-label]::before{content:attr(data-label);display:block;font:500 .66rem var(--mono);letter-spacing:.04em;
text-transform:uppercase;color:var(--muted)}}
@media print{.print-only{display:block}
.cover{break-after:page;page-break-after:always;padding-top:2cm}
.cover-brand{font:600 .8rem var(--mono);letter-spacing:.14em;text-transform:uppercase;color:#1f4e79;margin:0 0 .4rem}
.cover h1{font-size:1.9rem;margin:0 0 .3rem}.cover .status{margin:0 0 1.4rem}
.cover-result{display:flex;align-items:center;gap:1rem;margin:0 0 .3rem}.cover-result .pill{font-size:1.2rem;padding:.35rem .9rem}
.cover-score{font:600 1.2rem var(--mono)}.cover dl{grid-template-columns:9rem 1fr;margin:1.4rem 0}
.cover-qr{display:flex;align-items:center;gap:1.2rem;margin:1.4rem 0;padding:1rem;border:1px solid #bbb;border-radius:10px}
.cover-qr svg{flex:none;width:3.2cm;height:3.2cm}.cover-note{margin-top:2rem}}
@media print{:root{--bg:#fff;--card:#fff;--card-2:#fff;--fg:#000;--muted:#444;--line:#bbb;--accent:#1f4e79;
--ok:#1e6b3a;--ok-bg:#e3f2e8;--warn:#8a5a00;--warn-bg:#fdf1d6;--flag:#a3261c;--flag-bg:#fbe3e0;color-scheme:light}
body{font-size:11pt}main{max-width:none;padding:0}.nav,.noprint{display:none}
.card{border:none;padding:0;margin:0 0 1rem;break-inside:avoid-page;box-shadow:none;background:#fff}
.hero{grid-template-columns:1fr 1fr 1fr}code,.hash{color:#000}.g-val{animation:none;filter:none}.bar i{animation:none}
.tier2{break-before:page}h3{break-after:avoid}.keep,.scroll,tr,.frames{break-inside:avoid}a{color:inherit;text-decoration:none}}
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


def _scored(report: dict) -> str:
    """'out of 12 video segments and 2 audio segments scored', leaving out a kind with none."""
    parts = [_count(n, noun) for n, noun in ((report.get("video_segments", 0), "video segment"),
                                             (report.get("audio_segments", 0), "audio segment")) if n]
    return f"out of {' and '.join(parts)} scored" if parts else "no segment was scored"


def _ci(pair) -> str:
    return f" ({_pct(pair[0])} to {_pct(pair[1])})" if pair else ""


def _meter(score: float, val_thr: float | None) -> str:
    # The flag line is labelled above the bar and the threshold below, so
    # the two labels cannot collide when the threshold is close to 0.5.
    marks = '<div class="tick" style="left:50%"><span>0.50 flag line</span></div>'
    if val_thr is not None:
        marks += (f'<div class="tick below" style="left:{100 * val_thr:.1f}%"><span>'
                  f'inconclusive from {val_thr:.2f}</span></div>')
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


def _field_conditions_note(report: dict) -> str:
    """Plain-language warning when the video model set the result and field-condition
    results exist (compression, blur and low light raise its error rates)."""
    if "video" not in (report["confidence"].get("headline_modules") or []):
        return ""
    pf = (report.get("validation_summary") or {}).get("post_freeze") or {}
    if not pf.get("video_robustness_fixed_0_5"):
        return ""
    return ("<li>Heavy compression, motion blur and low light make the video model much less reliable: in "
            "tests it flagged up to half of real videos when footage was heavily compressed or blurred, and in "
            "low light it often found no face and missed every fake it could score. See the known error rates "
            "below.</li>")


def _audio_field_note(report: dict) -> str:
    """Plain-language warning when the voice model set the result and real-world audio
    results exist (it flags many real recordings, more so with echo or compression)."""
    if "audio" not in (report["confidence"].get("headline_modules") or []):
        return ""
    warning = (report.get("validation_summary") or {}).get("audio_field_warning")
    if warning:
        return f"<li>{_e(warning)}</li>"
    pf = (report.get("validation_summary") or {}).get("post_freeze") or {}
    for label, rows in (pf.get("audio_test_sets_fixed_0_5") or {}).items():
        m = rows.get("All clips") if label.startswith("In-the-Wild") else None
        if m and m.get("fpr") is not None:
            return (f"<li>On real-world recordings (In-the-Wild) the voice model wrongly flagged {_pct(m['fpr'])} of "
                    "real speech, most often in old, echoey or heavily compressed recordings. An audio flag is weak "
                    "evidence on its own unless the recording is clean.</li>")
    return ""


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


def _scored_models(report: dict) -> list[str]:
    """The trained models that scored this file ('video', 'audio'): only their error rates apply."""
    names = dict(zip(("video", "audio"), report.get("modules_used") or []))
    got = (report.get("confidence") or {}).get("breakdown") or {}
    out = []
    if names.get("video") in ("video_clip", "video_trained") and "video" in got:
        out.append("video")
    if names.get("audio") == "audio_w2v2" and "audio" in got:
        out.append("audio")
    return out


def _whole(x: float) -> str:
    return f"{100 * x:.0f}%"


def _rtfs_conditions(v: dict) -> dict:
    """The face model under field conditions on its locked test set (RTFS-10k), if recorded."""
    for label, rows in ((v.get("post_freeze") or {}).get("video_robustness_fixed_0_5") or {}).items():
        if label.startswith("RTFS-10k test"):
            return rows
    return {}


def _la_codecs(v: dict) -> dict:
    """The voice model's false positives by phone codec (ASVspoof 2021 LA), if recorded."""
    for label, cols in (v.get("audio_breakdowns_fixed_0_5") or {}).items():
        if label.startswith("ASVspoof 2021 LA") and "codec" in cols:
            return cols["codec"]
    return {}


def _trust(report: dict) -> list[str]:
    """One plain sentence per model that set the result: how often it is wrong on files like this."""
    v = report.get("validation_summary") or {}
    head = report["confidence"].get("headline_modules") or []
    out = []
    if "video" in head and "video" in _scored_models(report):
        fprs = [m["fpr"] for m in (v.get("in_distribution_test_sets_fixed_0_5") or {}).values() if m.get("fpr") is not None]
        hard = [m["fpr"] for name, m in _rtfs_conditions(v).items()
                if name not in ("Original",) and not m.get("failed") and m.get("fpr") is not None]
        indep = next((m["fpr"] for m in (v.get("independent_test_sets_fixed_0_5") or {}).values()
                      if m.get("fpr") is not None), None)
        parts = []
        if fprs:
            parts.append(f"On video like its training data, the face model wrongly flags "
                         f"{_whole(min(fprs))[:-1]}-{_whole(max(fprs))} of real videos.")
        tail = []
        if hard:
            tail.append(f"as much as {_whole(max(hard))} on heavily compressed or blurred video")
        if indep is not None:
            tail.append(f"{_whole(indep)} on a dataset it never saw")
        if tail:
            parts.append("That rises to " + ", and ".join(tail) + ", so a flag on footage like that is weak evidence.")
        if any(m.get("failed") for m in _rtfs_conditions(v).values()):
            parts.append("In low light it often finds no face at all.")
        if parts:
            out.append(" ".join(parts))
    if "audio" in head and "audio" in _scored_models(report):
        sets = v.get(AUDIO_SETS) or {}
        la = next((m for name, m in sets.items() if name.startswith("ASVspoof 2021 LA")), None)
        codecs = _la_codecs(v)
        if la and la.get("fpr") is not None:
            line = (f"On phone and internet-call audio the voice model wrongly flags {_pct(la['fpr'])} of real "
                    "speech")
            if codecs.get("none", {}).get("fpr") is not None:
                line += f" (on uncompressed audio, {_pct(codecs['none']['fpr'])})"
            if codecs.get("gsm", {}).get("fpr") is not None:
                line += f", and {_whole(codecs['gsm']['fpr'])} of GSM mobile-phone audio"
            out.append(line + ". A flag on phone-quality audio is weak evidence.")
        elif v.get("audio_field_warning"):
            out.append(v["audio_field_warning"])
    return out


def _rate_cells(m: dict) -> str:
    """Real files wrongly flagged, fakes caught, accuracy: coloured against the 10% / 85% targets."""
    fpr, tpr, acc = m.get("fpr"), m.get("tpr"), m.get("accuracy")
    def cell(x, good, label, neutral=False):
        if x is None:
            return f"<td class='na' data-label='{label}'>–</td>"
        cls = "na" if neutral else "pass" if good else "miss"
        return f"<td class='{cls}' data-label='{label}'>{_pct(x)}</td>"
    fail = m.get("failed")
    note = f"<small>no face found in {fail} of {m['n'] + fail} videos</small>" if fail else ""
    # When the model could not score many files, a low rate is not a good result: shown, not marked.
    first = cell(fpr, fpr is not None and fpr < 0.10, "Real flagged", neutral=bool(fail))
    return (first.replace("</td>", note + "</td>", 1) + cell(tpr, tpr is not None and tpr >= 0.85, "Fakes caught")
            + cell(acc, acc is not None and acc >= 0.85, "Accuracy"))


def _error_summary(report: dict) -> str:
    """One short table: the error rates of the model(s) that scored this file, current version only."""
    v = report.get("validation_summary") or {}
    groups = []
    if "video" in _scored_models(report):
        rows = [(name.split(" (")[0], m) for name, m in (v.get("in_distribution_test_sets_fixed_0_5") or {}).items()]
        groups.append(("Face model, on test videos like its training data", rows))
        rows = [(name.split(" (")[0], m) for name, m in (v.get("independent_test_sets_fixed_0_5") or {}).items()]
        groups.append(("Face model, on a dataset it never saw in training", rows))
        cond = _rtfs_conditions(v)
        order = ["Original", "15 frames per second", "480p, H.264 CRF 30", "360p, H.264 CRF 38", "Motion blur",
                 "Low light with sensor noise"]
        ranked = sorted(cond.items(), key=lambda kv: order.index(kv[0]) if kv[0] in order else len(order))
        groups.append(("Face model, the same test videos (RTFS-10k) under harder conditions", ranked))
    if "audio" in _scored_models(report):
        rows = [(name.split(" (")[0], m) for name, m in (v.get(AUDIO_SETS) or {}).items()]
        groups.append(("Voice model, on test sets it never saw", rows))
        codecs = _la_codecs(v)
        order = ["none", "opus", "g722", "alaw", "ulaw", "pstn", "gsm"]
        groups.append(("Voice model, phone and call audio by codec (ASVspoof 2021 LA)",
                       [(GROUP_LABELS.get(k, k), codecs[k]) for k in order if k in codecs]))
    groups = [(t, r) for t, r in groups if r]
    if not groups:
        return "<p>No trained model scored this file, so no measured error rate applies to it.</p>"
    body = "".join(f"<tr class='grp'><td colspan='4'>{_e(t)}</td></tr>"
                   + "".join(f"<tr><td>{_e(n)}</td>{_rate_cells(m)}</tr>" for n, m in rows)
                   for t, rows in groups)
    return ("<div class='scroll'><table class='rates'><tr><th>Test</th><th>Real files wrongly flagged</th>"
            f"<th>Fakes caught</th><th>Accuracy</th></tr>{body}</table></div>"
            "<p class='small'>At the fixed 0.5 cut-off. Green meets the project's targets (under 10% of real "
            "files wrongly flagged, 85% accuracy), red does not.</p>")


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
            parts.append(f"<rect x='{x:.1f}' y='{y + 4}' width='{w:.1f}' height='{lane_h - 8}' class='{cls}' "
                         f"data-lane='{_e(name)}' data-t='{start:.2f}'>"
                         f"<title>{_e(name)} {start:.1f}-{stop:.1f} s: score {score:.3f}</title></rect>")
    h = 8 + len(lanes) * (lane_h + 10) + 18
    axis = f"<text x='{left}' y='{h - 2}' class='tl-label'>0 s</text>" \
           f"<text x='{width - 10}' y='{h - 2}' class='tl-label' text-anchor='end'>{end:.1f} s</text>"
    return ("<h3>Where in the file</h3><div class='tl-wrap' data-end='{end:.3f}'><svg class='timeline' "
            "viewBox='0 0 {w} {h}' role='img' aria-label='Score of each scored segment over time'>{body}</svg></div>"
            "<p class='small'><span class='key tl-ok'></span> below 0.3 <span class='key tl-warn'></span> 0.3 to 0.5 "
            "<span class='key tl-flag'></span> 0.5 or above. Hover a mark for its time and score.</p>"
            ).format(w=width, h=h, end=end, body="".join(parts) + axis)


def _copy(value) -> str:
    """A copy button for a hash; shown only when the page's script can use the clipboard."""
    return f" <button class='copy noprint' type='button' data-copy='{_e(value)}' hidden>Copy</button>" if value else ""


def _cls(score: float) -> str:
    return "flag" if score >= 0.5 else "warn" if score >= 0.3 else "ok"


def _src(rid: str | None, file: str) -> str:
    """Image address: served by the web service, or next to report.html on disk."""
    return f"/report/{_e(rid)}/{_e(file)}" if rid else _e(file)


def _gauge(score: float, cls: str) -> str:
    off = 339.3 * (1 - min(1.0, max(0.0, score)))
    return (f"<svg class='gauge {cls}' viewBox='0 0 140 140' role='img' aria-label='Score {score:.3f} of 1'>"
            "<circle cx='70' cy='70' r='54' class='g-track'/>"
            f"<circle cx='70' cy='70' r='54' class='g-val' style='--off:{off:.1f}' transform='rotate(-90 70 70)'/>"
            f"<text x='70' y='74' class='g-num'>{score:.3f}</text><text x='70' y='94' class='g-cap'>of 1.000</text></svg>")


def _module_bars(report: dict) -> str:
    conf = report["confidence"]
    names = dict(zip(("video", "audio"), report.get("modules_used") or []))
    head = conf.get("headline_modules")
    rows = []
    for name, score in (conf.get("breakdown") or {}).items():
        kind = MODULE_TEXT.get(names.get(name), names.get(name) or name)
        note = "" if head is None or name in head else " (not used for the result)"
        rows.append(f"<div class='bar-row'><div class='bar-top'><span>{_e(name.capitalize())} · {_e(kind)}{note}</span>"
                    f"<b>{score:.3f}</b></div><div class='bar'><i class='{_cls(score)}' style='--w:{100 * score:.1f}%'>"
                    "</i></div></div>")
    return f"<div class='bars'>{''.join(rows)}</div>" if rows else "<p class='small'>No module produced a score.</p>"


def _frames(report: dict, rid: str | None) -> str:
    frames = (report.get("visuals") or {}).get("frames") or []
    if not frames:
        return ""
    names = dict(zip(("video", "audio"), report.get("modules_used") or []))
    kind = MODULE_TEXT.get(names.get("video"), "video check")
    cells = "".join(
        f"<figure class='frame {_cls(fr['score'])}' data-t='{fr['t']:.2f}' tabindex='0'>"
        f"<img src='{_src(rid, fr['file'])}' loading='lazy' "
        f"alt='Frame at {fr['t']:.1f} seconds, score {fr['score']:.2f}'><figcaption><span>{fr['t']:.1f} s</span>"
        f"<b>{fr['score']:.2f}</b></figcaption></figure>" for fr in frames)
    return (f"<div class='card' id='frames'><h3>What the {_e(kind)} saw</h3><p class='small'>The frames it scored, "
            "outlined red at 0.5 or above, amber from 0.3. Each is made from the verified working copy and "
            f"fingerprinted. Click one to enlarge it.</p><div class='frames'>{cells}</div></div>")


def _audio_panel(report: dict, rid: str | None) -> str:
    v = report.get("visuals") or {}
    wave, spec = v.get("waveform"), v.get("spectrogram")
    if not wave and not spec:
        return ""
    secs = (wave or spec)["seconds"] or 1.0
    names = dict(zip(("video", "audio"), report.get("modules_used") or []))
    kind = MODULE_TEXT.get(names.get("audio"), "audio check")
    svg = ""
    if wave and wave.get("peaks"):
        peaks, width, height = wave["peaks"], 1000, 120
        mid, n = height / 2, max(1, len(wave["peaks"]) - 1)
        top = " ".join(f"{i * width / n:.1f},{mid - hi * mid * 0.95:.1f}" for i, (lo, hi) in enumerate(peaks))
        bottom = " ".join(f"{i * width / n:.1f},{mid - lo * mid * 0.95:.1f}"
                          for i, (lo, hi) in reversed(list(enumerate(peaks))))
        windows = "".join(
            f"<rect class='wave-win {_cls(s)}' x='{a / secs * width:.1f}' y='0' width='{max(2.0, (b - a) / secs * width):.1f}' "
            f"height='{height}'><title>audio {a:.1f}-{b:.1f} s: score {s:.3f}</title></rect>"
            for a, b, s in (report.get("segments") or {}).get("audio", []) if s >= 0.3)
        svg = (f"<svg class='wave' viewBox='0 0 {width} {height}' preserveAspectRatio='none' role='img' "
               "aria-label='Audio waveform with high-scoring windows shaded'><defs><linearGradient id='wavegrad' "
               "x1='0' y1='0' x2='0' y2='1'><stop offset='0' stop-color='#38bdf8'/><stop offset='1' "
               f"stop-color='#818cf8'/></linearGradient></defs>{windows}<line class='wave-mid' x1='0' y1='{mid}' "
               f"x2='{width}' y2='{mid}'/><polygon class='wave-env' points='{top} {bottom}'/></svg>")
    img = (f"<img class='spectro' src='{_src(rid, spec['file'])}' alt='Spectrogram: time left to right, "
           "pitch bottom to top'>") if spec else ""
    return (f"<div class='card' id='audio'><h3>What the {_e(kind)} heard</h3><p class='small'>The waveform, with windows "
            "scored 0.3 or above shaded (red 0.5 or above), and the spectrogram beneath it: time runs left to "
            f"right, pitch bottom to top.</p><div class='scrub' data-seconds='{secs:.2f}' data-windows='"
            + _e(json.dumps([[round(a, 2), round(b, 2), round(s, 4)] for a, b, s in (report.get("segments") or {}).get("audio", [])]))
            + f"'>{svg}{img}</div><p class='scrub-read small' aria-live='polite'></p>"
            f"<div class='axis'><span>0 s</span><span>{secs:.1f} s</span>"
            "</div></div>")


def _player(report: dict, pb: dict | None) -> str:
    """The file itself, with each model's scores laid out under it on the same clock. The page's
    script moves a playhead along them while it plays; without the script it is a plain player."""
    if not pb:
        return ""
    segs = report.get("segments") or {}
    lanes = [(name, segs[name]) for name in ("video", "audio") if segs.get(name)]
    dur = (report["file"].get("media") or {}).get("duration_seconds") or 0
    # The file's own length when known; a scoring window may run past the last frame.
    end = dur or max([r[1] for _, rows in lanes for r in rows] or [1.0])
    url, tag = _e(pb["url"]), "video" if pb["kind"] == "video" else "audio"
    media = (f"<div class='pl-stage {tag}'><{tag} class='pl-media' controls playsinline preload='metadata'>"
             f"<source src='{url}' type='{_e(pb['mime'])}'>Your browser cannot play this file.</{tag}></div>")
    rows = []
    for name, segments in lanes:
        marks = "".join(
            f"<i class='{_cls(sc)}' style='left:{100 * a / end:.2f}%;width:{max(0.6, 100 * (min(b, end) - a) / end):.2f}%' "
            f"data-a='{a:.2f}' data-b='{b:.2f}' title='{_e(name)} {a:.1f} to {b:.1f} s: score {sc:.3f}'></i>"
            for a, b, sc in segments if a < end)
        rows.append(f"<div class='pl-lane'><span class='pl-name'>{_e(name.capitalize())}</span>"
                    f"<div class='pl-bar' data-lane='{_e(name)}'>{marks}<span class='pl-ph' hidden></span></div></div>")
    chips = "".join(f"<span class='pl-chip' data-lane='{_e(n)}' data-name='{_e(n.capitalize())}'>"
                    f"<span>{_e(n.capitalize())}</span><b>–</b></span>"
                    for n, _ in lanes)
    track = (f"<div class='pl-track' data-end='{end:.3f}' data-segs='"
             + _e(json.dumps({n: [[round(a, 2), round(b, 2), round(sc, 4)] for a, b, sc in r] for n, r in lanes}))
             + f"'>{''.join(rows)}<div class='pl-axis'><span>0 s</span><span>{end:.1f} s</span></div></div>") if lanes else ""
    source = ("a copy converted for browsers; the analysis used the original"
              if pb.get("converted") else "the examined file, byte for byte")
    return ("<div class='card player noprint' id='player'><div class='pl-head-row'><h3>Play the file</h3>"
            + (f"<div class='pl-now' hidden><span class='pl-t'>0.0 s</span>{chips}</div>" if lanes else "")
            + f"</div>{media}{track}<p class='small'>This plays {source}. "
            + ("Each mark is a scored frame or stretch of sound: green below 0.3, amber 0.3 to 0.5, red 0.5 "
               "or above. Tap to jump." if lanes else "No model scored any part of this file.")
            + "</p></div>")


def _tier1(report: dict, rid: str | None = None, pb: dict | None = None) -> str:
    conf, f = report["confidence"], report["file"]
    label, cls = BANDS.get(conf.get("decision_band"), BANDS["no_score"])
    score = conf.get("overall_score")
    media = f.get("media") or {}
    kinds = [k for k, flag in (("video", media.get("has_video")), ("audio", media.get("has_audio"))) if flag]
    wc = ((report.get("examination") or {}).get("5.4_results_and_details") or {}).get("working_copy") or {}
    verdict = ("<div class='card verdict-card'>" + (_gauge(score, cls) if score is not None else "")
               + f"<span class='band {cls}'>{_e(label)}</span>"
               + (f"<span class='score'>Score <b>{_num(score, 3)}</b> of 1.000</span>" if score is not None else "")
               + f"<p class='small'>{_e(BAND_TEXT.get(conf.get('decision_band'), ''))}</p></div>")
    models = ("<div class='card'><h3>Model scores</h3>" + _module_bars(report) + _basis(report)
              + (_meter(score, conf.get("val_threshold_used_for_band")) if score is not None else "") + "</div>")
    evidence = ("<div class='card'><h3>File examined</h3><dl>"
                f"<dt>File name</dt><dd>{_e(f.get('filename'))}</dd>"
                f'<dt>SHA-256</dt><dd class="hash">{_e(f.get("sha256"))}{_copy(f.get("sha256"))}</dd>'
                f"<dt>Size</dt><dd>{f.get('size_bytes', 0):,} bytes</dd>"
                f"<dt>Contains</dt><dd>{_e(' and '.join(kinds) or 'no audio or video stream')}"
                + (f", {media['duration_seconds']:.1f} s" if media.get("duration_seconds") else "") + "</dd></dl>"
                + ("<div class='chips'><span class='pill ok'>Working copy verified: hashes match</span></div>"
                   if wc.get("matches_original") else "") + "</div>")
    trust = _trust(report)
    meaning = (
        "<div class='card meaning'><h3>What this means</h3>"
        + "".join(f"<p class='trust'>{_e(t)}</p>" for t in trust)
        + "<p class='small'>The score is not a probability that the file is fake. Not flagged does not mean "
        "authentic. This report is unsigned and gives no examiner opinion.</p></div>")
    timeline = _timeline(report)
    # With the player on the page its score track shows the same thing; the timeline stays for print.
    tl_cls = "card print-only" if pb else "card"
    return ("<section class='tier1' id='summary'><div class='tier'>Tier 1: summary for investigators</div>"
            "<h2>What the analysis found</h2>"
            f"<div class='hero'>{verdict}{models}{evidence}</div>" + _player(report, pb)
            + "".join(f'<div class="callout">{_e(w)}</div>' for w in _warnings(report))
            # Notes are facts about the file (e.g. no audio stream), not warnings.
            + "".join(f'<div class="callout info">Note from the analysis: {_e(n)}</div>'
                      for n in report.get("notes", []))
            + meaning + _frames(report, rid) + _audio_panel(report, rid)
            + (f"<div class='{tl_cls}' id='timeline'>{timeline}</div>" if timeline else "") + "</section>")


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
        f"<tr><td>{_e(x['module'])}</td><td class='nw'>{_num(x['segment_seconds'][0])} to "
        f"{_num(x['segment_seconds'][1])} s</td><td class='nw'>{_num(x['anomaly_score'], 3)}</td>"
        f"<td>{_e(', '.join(ANOMALY_TEXT.get(t, t.replace('_', ' ')) for t in x['anomaly_types']))}</td></tr>"
        for x in shown)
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


def _locked_on(v: dict) -> str:
    st = str(v.get("status") or "")
    return st.split("_", 1)[1] if st.startswith("frozen_") else ""


def _validation(report: dict) -> str:
    """Known error rates: a short table for the model(s) that scored this file, and every test set
    behind it one click away. Results of a model no longer in use stay in the JSON report only."""
    v = report.get("validation_summary") or {}
    audio = v.get(AUDIO_SETS)
    if not any(isinstance(v.get(key), dict) for key, _ in VALIDATION_SETS) and not isinstance(audio, dict):
        note = v.get("note") or "No validation summary is bundled with this build."
        return f"<h3 id='error-rates'>Known error rates</h3><p>{_e(note)}</p>"
    models = _scored_models(report)
    locked = _locked_on(v)
    parts = ["<details class='fold' id='error-rates' open data-stay-open><summary><h3>Known error rates</h3>"
             "<span class='small'>How often the model that scored this file is wrong</span></summary>",
             _error_summary(report)]
    detail = []
    if "video" in models:
        detail.append(f"<p class='small'>Face model: {_e(v.get('model'))}.</p>")
        detail += [_metrics_table(title, v[key]) for key, title in VALIDATION_SETS if isinstance(v.get(key), dict)]
        if v.get("conclusion"):
            detail.append(f"<div class='callout info'>{_e(v['conclusion'])}</div>")
    if "audio" in models and isinstance(audio, dict):
        detail.append(f"<p class='small'>Voice model: {_e(v.get('audio_model'))}.</p>")
        detail.append(_metrics_table("Audio model test sets", audio))
        for label, cols in (v.get("audio_breakdowns_fixed_0_5") or {}).items():
            for col, groups in cols.items():
                if col in BREAKDOWN_TITLES and all(m.get("n_real") for m in groups.values()):
                    shown = {f"{GROUP_LABELS.get(g, g)} ({m['n_real']} real)": m for g, m in groups.items()}
                    detail.append(_metrics_table(f"Audio model by {BREAKDOWN_TITLES[col]}: {label}", shown))
        if v.get("audio_conclusion"):
            detail.append(f"<div class='callout info'>{_e(v['audio_conclusion'])}</div>")
    detail.append(_post_freeze(v.get("post_freeze"), replaced="previous_audio_model" in v, models=models))
    if any(detail):
        parts.append("<details class='fold sub' open><summary><h3>Every test set, with "
                     "95% confidence intervals</h3></summary>"
                     + (f"<p class='small'>The main results were locked on {_e(locked)}, and a test fails if "
                        "they change. Tests run later each had their plan written first.</p>" if locked else "")
                     + "".join(detail) + "</details>")
    return "".join(parts) + "</details>"


POST_FREEZE_SECTIONS = (
    ("video_robustness_fixed_0_5", "Video model under field conditions"),
    ("audio_test_sets_fixed_0_5", "Audio model on further test sets"),
    ("audio_field_conditions_fixed_0_5", "Audio model under field conditions"),
)
# Breakdowns shown in the report; others (e.g. by vocoder, all fakes) stay in the JSON only.
BREAKDOWN_TITLES = {"source": "where the speech came from", "codec": "codec"}
GROUP_LABELS = {
    "asvspoof": "ASVspoof 2019 LA speech (VCTK, as in training)", "vcc2018": "Voice Conversion Challenge 2018 speech",
    "vcc2020": "Voice Conversion Challenge 2020 speech", "nocodec": "No codec",
    "low_mp3": "MP3, low bit rate", "high_mp3": "MP3, high bit rate", "low_m4a": "M4A, low bit rate",
    "high_m4a": "M4A, high bit rate", "low_ogg": "OGG, low bit rate", "high_ogg": "OGG, high bit rate",
    "mp3m4a": "MP3 then M4A", "oggm4a": "OGG then M4A",
    "alaw": "A-law (telephone)", "ulaw": "\u03bc-law (telephone)", "gsm": "GSM (mobile phone)",
    "g722": "G.722 (wideband VoIP)", "opus": "Opus (VoIP)", "pstn": "PSTN (landline)", "none": "No codec",
}


def _post_freeze(pf: dict | None, replaced: bool = False, models=("video", "audio")) -> str:
    """Tests run after the main results were locked, for the models that scored this file. Audio
    results recorded for a voice model that has since been replaced are left out."""
    if not isinstance(pf, dict):
        return ""
    keep = {key for key, _ in POST_FREEZE_SECTIONS
            if (key.startswith("video") and "video" in models) or (key.startswith("audio") and "audio" in models
                                                                    and not replaced)}
    if not keep:
        return ""
    parts = [f"<p><b>Later tests, on harder files ({_e(pf.get('status', '').replace('post_freeze_', ''))})</b></p>"]
    for key, title in POST_FREEZE_SECTIONS:
        if key not in keep:
            continue
        for label, rows in (pf.get(key) or {}).items():
            # Files the model could not score (e.g. no face found) are named, not hidden.
            shown = {(f"{name} (no score for {m['failed']} of {m['n'] + m['failed']} files)"
                      if m.get("failed") else name): m for name, m in rows.items()}
            parts.append(_metrics_table(f"{title}: {label}", shown))
    for label, cols in ((pf.get("audio_breakdowns_fixed_0_5") or {}) if "audio_test_sets_fixed_0_5" in keep
                        else {}).items():
        for col, groups in cols.items():
            # Only where every group has real clips, so each row has a false-positive rate.
            if col in BREAKDOWN_TITLES and all(m.get("n_real") for m in groups.values()):
                shown = {f"{GROUP_LABELS.get(g, g)} ({m['n_real']} real)": m for g, m in groups.items()}
                parts.append(_metrics_table(f"Audio model by {BREAKDOWN_TITLES[col]}: {label}", shown))
    for note in pf.get("conclusions", []):
        # Each conclusion is about one model; keep those about a model whose sections are shown.
        about_audio = any(k in note.lower() for k in ("voice", "speech"))
        if (about_audio and "audio_test_sets_fixed_0_5" in keep) or (not about_audio and "video_robustness_fixed_0_5" in keep):
            parts.append(f"<div class='callout info'>{_e(note)}</div>")
    return "".join(parts)


def _custody(report: dict, rid: str | None) -> str:
    f = report["file"]
    wc = (report.get("examination", {}).get("5.4_results_and_details", {}) or {}).get("working_copy") or {}
    links = (f" Full trail: <a href='/report/{_e(rid)}/audit'>audit log</a>, "
             f"<a href='/report/{_e(rid)}.json'>JSON report</a>.") if rid else ""
    return ("<h3 id='custody'>Chain of custody</h3><dl>"
            f'<dt>Original SHA-256</dt><dd class="hash">{_e(f.get("sha256"))}{_copy(f.get("sha256"))}</dd>'
            f'<dt>Working copy SHA-256</dt><dd class="hash">{_e(wc.get("sha256") or "not recorded")}'
            f'{_copy(wc.get("sha256"))}</dd>'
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
    if not c.get("checks") and not any((c.get("recorded_fields") or {}).values()):
        return ""  # no statement was given, so there is nothing to compare
    rows = "".join(f"<tr><td>{_e(x.get('check', '').replace('_', ' '))}</td>"
                   f"<td>{_e(x.get('status', '').replace('_', ' '))}</td><td>{_e(x.get('detail'))}</td></tr>"
                   for x in c.get("checks", []))
    table = (f"<div class='scroll'><table><tr><th>Check</th><th>Status</th><th>Detail</th></tr>{rows}"
             "</table></div>") if rows else "<p>No statement fields were provided to check.</p>"
    flag = "<div class='callout'>At least one check needs review.</div>" if c.get("any_review_needed") else ""
    return (f"<h3>Statement and file metadata</h3>{flag}{table}"
            "<p class='small'>Compares the statement with the file's own metadata. Metadata is easy to edit, so "
            "agreement is not proof either way.</p>")


def _fold(fid: str, title: str, hint: str, body: str, stay_open: bool = False) -> str:
    """A section that folds on screen. It is written open, so a saved copy and print show it; the page's
    script folds it unless it should stay open."""
    if not body:
        return ""
    return (f"<details class='fold' id='{fid}' open{' data-stay-open' if stay_open else ''}><summary><h3>{_e(title)}</h3>"
            f"<span class='small'>{_e(hint)}</span></summary>{body}</details>")


def _tier2(report: dict, rid: str | None) -> str:
    limits = "".join(f"<li>{_e(x)}</li>" for x in report.get("limitations", []))
    strip = lambda html_, tag: html_.replace(tag, "", 1)
    return ('<section class="card tier2" id="technical"><div class="tier">Tier 2: technical detail for analysts</div>'
            "<h2>How the result was reached</h2>"
            + _fold("breakdown", "Scores and flagged moments", "each model's score, and every moment that crossed 0.5",
                    strip(_modules(report), "<h3>Score breakdown</h3>") + _findings(report))
            + _validation(report) + _custody(report, rid)
            + _fold("statement", "Statement and file metadata", "the officer's statement against the file's metadata",
                    strip(_consistency(report), "<h3>Statement and file metadata</h3>"), stay_open=True)
            + _fold("examination", "Examination record", "SWGDE 18-Q-002 section 5: request, items, methods, results",
                    strip(_examination(report), "<h3>Examination record (SWGDE 18-Q-002 section 5)</h3>"))
            + _fold("limitations", "Limitations", "what this analysis cannot tell you",
                    f"<ul>{limits}</ul><p><i>{_e(report.get('disclosure_note'))}</i></p>")
            + "</section>")


JUMPS = (("summary", "Summary"), ("player", "Play"), ("frames", "Frames"), ("audio", "Voice"),
         ("technical", "Details"), ("error-rates", "Error rates"), ("custody", "Chain of custody"), ("examination", "Examination record"))


def _jump(body: str) -> str:
    """Links to the report's sections, only those this report has."""
    links = "".join(f"<a href='#{key}'>{label}</a>" for key, label in JUMPS
                    if f"id='{key}'" in body or f'id="{key}"' in body)
    return f"<nav class='jump noprint' aria-label='Report sections'>{links}</nav>"


def _qr(text: str) -> str:
    """A QR code as inline SVG, or nothing where the optional segno package is missing."""
    try:
        import segno
    except ImportError:
        return ""
    return segno.make(text, error="m").svg_inline(scale=3, dark="#0f1720", light="#ffffff", border=2)


def _cover(report: dict, rid: str | None, link: str | None) -> str:
    """The first printed page: what was examined, the result and how to find the live report.
    Hidden on screen."""
    conf, f = report["confidence"], report["file"]
    general = (report.get("examination") or {}).get("5.1_general", {})
    auth = (report.get("examination") or {}).get("5.7_authorization", {})
    label, cls = BANDS.get(conf.get("decision_band"), BANDS["no_score"])
    score = conf.get("overall_score")
    wc = ((report.get("examination") or {}).get("5.4_results_and_details") or {}).get("working_copy") or {}
    rows = [("Case", _val(general.get("case_identifier"))), ("File", _e(f.get("filename"))),
            ("Generated", _e(general.get("report_date_utc", "not recorded"))), ("Report ID", _e(rid or "local file")),
            ("SHA-256", f"<span class='hash'>{_e(f.get('sha256'))}</span>"),
            ("Working copy", "verified: hashes match" if wc.get("matches_original") else "not recorded")]
    qr = _qr(link) if link else ""
    find = (f"<div class='cover-qr'>{qr}<p class='small'>Scan to open this report online (sign-in required):"
            f"<br><span class='hash'>{_e(link)}</span></p></div>") if link else ""
    return ("<section class='cover print-only'><p class='cover-brand'>DeepTrace · Media forensics</p>"
            "<h1>Synthetic media analysis report</h1>"
            f"<p class='status'>{_e(auth.get('status', 'UNSIGNED'))}</p>"
            f"<div class='cover-result'><span class='pill {cls}'>{_e(label)}</span>"
            + (f"<span class='cover-score'>score {score:.3f} of 1.000</span>" if score is not None else "")
            + f"</div>{_basis(report)}<dl>" + "".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in rows) + "</dl>"
            + find + "<p class='small cover-note'>The score is not a probability that the file is fake, and the "
            "result is not a verdict. Known error rates, the chain of custody and the examination record follow.</p>"
            "</section>")


def render_page(report: dict, rid: str | None = None, banner: str = "", header: str = "",
                extra_css: str = "", footer: str = "", head_extra: str = "", link: str | None = None,
                playback: dict | None = None) -> str:
    """The whole report as one HTML document. `banner` and `header` are trusted HTML.
    `playback` ({url, kind, mime, converted}) adds a player for the file, served by the web service."""
    general = (report.get("examination") or {}).get("5.1_general", {})
    auth = (report.get("examination") or {}).get("5.7_authorization", {})
    nav = (f"<div class='nav'><a href='/'>Analyse another file</a><a href='/report/{_e(rid)}.json'>JSON</a>"
           f"<a href='/report/{_e(rid)}/audit'>Audit log</a><a href='/compare?r={_e(rid)}'>Compare</a>"
           "<button class='btnlink noprint' type='button' data-print "
           "hidden>Print / Save PDF</button><span class='noprint js-hide'>Print or save as PDF with your browser's "
           "print command.</span></div>") if rid else ""
    case = general.get("case_identifier")
    body = _tier1(report, rid, playback) + _tier2(report, rid)
    return (
        '<!doctype html><html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">'
        f"<title>DeepTrace report {_e(report['file'].get('sha256', '')[:12])}</title>"
        f"{head_extra}<style>{CSS}{extra_css}</style></head><body>{header}<main id='main'>{_cover(report, rid, link)}"
        f"{banner}{nav}"
        f"<p class='meta'>DeepTrace report v{_e(report.get('report_version'))} · generated "
        f"{_e(general.get('report_date_utc', 'date not recorded'))}"
        + (f" · case {_val(case)}" if case else "") + "</p>"
        f"<h1>{_e(general.get('title', 'DeepTrace Synthetic Media Analysis Report'))}</h1>"
        f"<p class='status'>{_e(auth.get('status', 'UNSIGNED'))}</p>"
        + _jump(body) + body
        + "<footer>Single document. Generated by DeepTrace from report.json; the JSON report and the "
        "audit log are the record of this analysis.</footer></main>" + footer + "</body></html>")
