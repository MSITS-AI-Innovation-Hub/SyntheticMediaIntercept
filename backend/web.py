"""DeepTrace web service (Week 6): login, upload, report retrieval.

Environment:
  DEEPTRACE_USERS            JSON {"user": "pbkdf2$iterations$salt_hex$hash_hex"}  (required)
  DEEPTRACE_SESSION_SECRET   random string for signing session cookies (required)
  DEEPTRACE_REPORTS          report directory (default ./reports)
  DEEPTRACE_MAX_MB           max upload size, default 200
  DEEPTRACE_RETENTION_HOURS  demo mode only: reports older than this are deleted, default 24
  DEEPTRACE_DEMO             "1" shows the no-real-case-media banner and deletes the working copy
                             (the playback copy stays with the report until the report is deleted)
  DEEPTRACE_COOKIE_SECURE    "0" only for local http testing; default "1"
  DEEPTRACE_ORIGIN_SECRET    if set, requests must carry a matching X-Origin-Verify header (CloudFront)
  DEEPTRACE_GUEST_CODE       if set, /guest/<code> signs a visitor in as "guest" with no password (for a QR code)
  DEEPTRACE_GUEST_UNTIL      when that link stops working, UTC, e.g. 2026-12-05T06:00:00Z (required with the code)
  DEEPTRACE_GUEST_RUNS       analyses a guest may start per hour from one address, default 6

Not a production system. It has one login realm, no per-user case separation and no
malware scanning. See docs/aws-deployment-design.md for what a DPS deployment would add.
"""
from __future__ import annotations

import functools
import hashlib
import html
import hmac
import json
import os
import re
import shutil
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response

from . import playback, report, report_html, ui
from .ingest import AuditLog, sha256_of
from .pipeline import analyze

ROOT = Path(__file__).resolve().parent.parent
REPORTS = Path(os.environ.get("DEEPTRACE_REPORTS", ROOT / "reports"))
MAX_BYTES = int(float(os.environ.get("DEEPTRACE_MAX_MB", "200")) * 1024 * 1024)
RETENTION_S = float(os.environ.get("DEEPTRACE_RETENTION_HOURS", "24")) * 3600
DEMO = os.environ.get("DEEPTRACE_DEMO", "0") == "1"
SECURE = os.environ.get("DEEPTRACE_COOKIE_SECURE", "1") == "1"
ALLOWED = {".mp4", ".mov", ".avi", ".mp3", ".wav", ".m4a"}
CONTEXT_FIELDS = ("case_id", "requestor_name", "requestor_organization", "request_date", "request_purpose",
                  "request_authority", "submitter", "collection_method", "date_collected", "organization",
                  "claimed_source", "claimed_time", "claimed_conditions", "notes")
ID_RE = re.compile(r"^[0-9a-f]{12}$")
_lock = threading.Lock()
_fails: dict[str, list[float]] = {}
_fails_lock = threading.Lock()  # /login is a sync route, so it runs on several threads
app = FastAPI(title="DeepTrace", docs_url=None, redoc_url=None, openapi_url=None)
ORIGIN_SECRET = os.environ.get("DEEPTRACE_ORIGIN_SECRET", "")
# The demo's public address, for the report link printed on a report's cover; empty: no link.
PUBLIC_URL = os.environ.get("DEEPTRACE_PUBLIC_URL", "").rstrip("/")
GUEST_USER = "guest"
GUEST_RUNS = int(os.environ.get("DEEPTRACE_GUEST_RUNS", "6"))
_guest_runs: dict[str, list[float]] = {}
_guest_lock = threading.Lock()


def _guest_until() -> float | None:
    """When the guest link expires, or None when there is no usable guest link.
    A code shorter than 16 characters is treated as no code, so a guessable one never works."""
    code = os.environ.get("DEEPTRACE_GUEST_CODE", "")
    until = os.environ.get("DEEPTRACE_GUEST_UNTIL", "")
    if len(code) < 16 or not until:
        return None
    try:
        return datetime.fromisoformat(until.replace("Z", "+00:00")).astimezone(timezone.utc).timestamp()
    except ValueError:
        return None


@app.middleware("http")
async def _origin_check(request: Request, call_next):
    """Behind CloudFront only: reject requests that did not come through the distribution."""
    if ORIGIN_SECRET and request.url.path != "/healthz":
        if not hmac.compare_digest(request.headers.get("x-origin-verify", ""), ORIGIN_SECRET):
            return PlainTextResponse("forbidden", status_code=403)
    return await call_next(request)


@app.on_event("startup")
def _start_purger() -> None:
    def loop():
        while True:
            try:
                REPORTS.mkdir(parents=True, exist_ok=True)
                _purge()
            except Exception:
                pass
            time.sleep(3600)
    threading.Thread(target=loop, daemon=True).start()


def _secret() -> bytes:
    s = os.environ.get("DEEPTRACE_SESSION_SECRET")
    if not s:
        raise RuntimeError("DEEPTRACE_SESSION_SECRET is not set")
    return s.encode()


def hash_password(pw: str, iterations: int = 310_000) -> str:
    salt = os.urandom(16)
    h = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt, iterations)
    return f"pbkdf2${iterations}${salt.hex()}${h.hex()}"


def _check_pw(pw: str, stored: str) -> bool:
    try:
        _, it, salt, h = stored.split("$")
        got = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), int(it))
        return hmac.compare_digest(got.hex(), h)
    except Exception:
        return False


def _sign(user: str, exp: int) -> str:
    msg = f"{user}|{exp}"
    return msg + "|" + hmac.new(_secret(), msg.encode(), hashlib.sha256).hexdigest()


def _user_from(request: Request) -> str | None:
    tok = request.cookies.get("dt_session", "")
    try:
        user, exp, sig = tok.rsplit("|", 2)
        good = hmac.new(_secret(), f"{user}|{exp}".encode(), hashlib.sha256).hexdigest()
        if hmac.compare_digest(sig, good) and int(exp) > time.time():
            return user
    except Exception:
        pass
    return None


def _audit(event: str, **fields) -> None:
    AuditLog(REPORTS / "_service_audit.jsonl").record(event, **fields)


def _purge() -> None:
    """Demo mode only. Outside it reports and audit logs are case records,
    and deleting them is an examiner's decision, not a timer's."""
    if not DEMO:
        return
    now = time.time()
    for d in REPORTS.glob("*"):
        if d.is_dir() and ID_RE.match(d.name) and now - d.stat().st_mtime > RETENTION_S:
            shutil.rmtree(d, ignore_errors=True)
            _audit("report_purged_retention", report_id=d.name)


BANNER = ('<p class="banner"><b>Demonstration system.</b> Do not upload DPS data or real case media. '
          'Scores are not validated for forensic use and are not a verdict. Reports, and the copy of each '
          'file kept for playback, are deleted after 24 hours.</p>')


def _html(doc: str) -> HTMLResponse:
    return HTMLResponse(doc, headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                                      "Content-Security-Policy": "default-src 'self'; style-src 'unsafe-inline'",
                                      "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer"})


def _banner() -> str:
    return BANNER if DEMO else ""


def _login_form(msg: str = "") -> HTMLResponse:
    return _html(ui.login_page(_banner(), msg))


@app.get("/healthz")
def healthz():
    return PlainTextResponse("ok")


STATIC_FILES = ("app.js", "theme.js", "report.js")


@app.get("/static/{name}")
def static_js(name: str):
    if name not in STATIC_FILES:
        raise HTTPException(404, "not found")
    return Response((Path(__file__).parent / "static" / name).read_bytes(), media_type="text/javascript",
                    headers={"Cache-Control": "no-cache", "X-Content-Type-Options": "nosniff"})


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    user = _user_from(request)
    if not user:
        return _login_form()
    return _html(ui.dashboard_page(user, _banner(), _all_summaries(), MAX_BYTES, ALLOWED,
                                   guest_until=_guest_until() if user == GUEST_USER else None))


def _client_ip(request: Request) -> str:
    """The viewer's address, for rate limiting and the audit log.

    Behind CloudFront every request arrives from an edge address, which
    would put many viewers in one rate-limit bucket. CloudFront appends
    the viewer address as the last X-Forwarded-For entry (earlier entries
    are whatever the client sent). That is trusted only when the origin
    secret proves the request came through CloudFront; the middleware has
    already rejected any request without it.
    """
    if ORIGIN_SECRET:
        forwarded = request.headers.get("x-forwarded-for", "").split(",")[-1].strip()
        if forwarded:
            return forwarded
    return request.client.host if request.client else "?"


@functools.lru_cache(maxsize=1)
def _dummy_hash() -> str:
    # Unknown users are checked against this, at the default cost, so the
    # response time does not reveal which usernames exist.
    return hash_password(os.urandom(16).hex())


@app.post("/login")
def login(request: Request, username: str = Form(...), password: str = Form(...)):
    ip = _client_ip(request)
    now = time.time()
    with _fails_lock:
        recent = [t for t in _fails.get(ip, []) if now - t < 900]
    if len(recent) >= 5:
        _audit("login_blocked_rate_limit", ip=ip)
        raise HTTPException(429, "too many attempts; wait 15 minutes")
    users = json.loads(os.environ.get("DEEPTRACE_USERS", "{}"))
    stored = users.get(username)
    ok = _check_pw(password, stored or _dummy_hash())
    if not (stored and ok):
        with _fails_lock:
            _fails[ip] = [t for t in _fails.get(ip, []) if now - t < 900] + [now]
        _audit("login_failed", ip=ip, username=username[:40])
        return _login_form("Sign-in failed.")
    _audit("login_ok", ip=ip, username=username)
    r = RedirectResponse("/", status_code=303)
    r.set_cookie("dt_session", _sign(username, int(now + 3600)), httponly=True, secure=SECURE,
                 samesite="strict", max_age=3600)
    return r


def _recent_fails(ip: str, now: float) -> int:
    with _fails_lock:
        return len([t for t in _fails.get(ip, []) if now - t < 900])


def _record_fail(ip: str, now: float) -> None:
    with _fails_lock:
        _fails[ip] = [t for t in _fails.get(ip, []) if now - t < 900] + [now]


@app.get("/guest/{code}")
def guest(request: Request, code: str):
    """The link behind the Showcase QR code: signs the visitor in as "guest" until the link expires.

    It answers with a page that moves on to the dashboard itself rather than a redirect, so the
    strict session cookie is sent on the next request even when the link was opened from a camera
    app. Wrong codes count towards the same rate limit as wrong passwords."""
    ip = _client_ip(request)
    now = time.time()
    if _recent_fails(ip, now) >= 5:
        _audit("login_blocked_rate_limit", ip=ip)
        raise HTTPException(429, "too many attempts; wait 15 minutes")
    until = _guest_until()
    expected = os.environ.get("DEEPTRACE_GUEST_CODE", "")
    if until is None or not hmac.compare_digest(code.encode(), expected.encode()) or now >= until:
        _record_fail(ip, now)
        _audit("guest_link_refused", ip=ip, expired=bool(until and now >= until))
        return _login_form("This guest link is not valid or has expired. Ask the team for a sign-in.")
    _audit("login_guest_link", ip=ip)
    exp = int(min(now + 2 * 3600, until))
    r = _html(ui.guest_page())
    r.set_cookie("dt_session", _sign(GUEST_USER, exp), httponly=True, secure=SECURE, samesite="strict",
                 max_age=max(1, exp - int(now)))
    return r


def _guest_allowance(request: Request) -> None:
    """Guests share one open account, so each address may start only a few analyses an hour."""
    ip = _client_ip(request)
    now = time.time()
    with _guest_lock:
        runs = [t for t in _guest_runs.get(ip, []) if now - t < 3600]
        if len(runs) >= GUEST_RUNS:
            _audit("guest_upload_limited", ip=ip)
            raise HTTPException(429, f"guests can analyse {GUEST_RUNS} files an hour; try again later")
        _guest_runs[ip] = runs + [now]


@app.post("/logout")
def logout():
    r = RedirectResponse("/", status_code=303)
    r.delete_cookie("dt_session")
    return r


def _analyze_one(path: Path, ctx: dict) -> dict:
    # One analysis at a time: the models are large and share one cache.
    with _lock:
        return analyze(path, ctx, REPORTS)


def _playback(rid: str) -> None:
    """The copy a browser can play, made from the verified working copy after the analysis."""
    d = REPORTS / rid
    try:
        f = json.loads((d / "report.json").read_text())["file"]
        work = d / "working_copy" / (f.get("stored_as") or f["filename"])
        playback.make(work, f.get("media") or {}, d, AuditLog(d / "audit.jsonl"))
    except Exception as exc:  # playback is a convenience; the report stands without it
        _audit("playback_copy_failed", report_id=rid, reason=f"{type(exc).__name__}: {exc}")


def _finish(result: dict, user: str) -> str:
    rid = Path(result["files"]["report_json"]).parent.name
    _playback(rid)
    if DEMO:
        shutil.rmtree(REPORTS / rid / "working_copy", ignore_errors=True)
        _audit("working_copy_deleted_demo_mode", report_id=rid)
    _audit("analysis_done", user=user, report_id=rid)
    return rid


# Background analyses started by the upload page (?mode=async). Progress is read
# from the file's own audit log, so the steps shown are the steps recorded.
_jobs: dict[str, dict] = {}
_jobs_lock = threading.Lock()
EVENT_STEP = {"ingest": "hashed", "working_copy_created": "working_copy", "video_analysis": "video",
              "video_fallback": "video", "audio_analysis": "audio", "audio_fallback": "audio",
              "report_generated": "report", "playback_copy_created": "playback",
              "playback_copy_failed": "playback"}


def _run_job(jid: str, tmp: Path, path: Path, ctx: dict, user: str) -> None:
    try:
        rid = _finish(_analyze_one(path, ctx), user)
        update = {"state": "done", "report_url": f"/report/{rid}"}
    except Exception as exc:
        update = {"state": "failed", "error": f"{type(exc).__name__}: {exc}"}
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    with _jobs_lock:
        _jobs[jid].update(update)


def _start_job(tmp: Path, path: Path, ctx: dict, user: str) -> str:
    rid = sha256_of(path)[:12]
    log = REPORTS / rid / "audit.jsonl"
    offset = len(log.read_text().splitlines()) if log.exists() else 0
    jid = os.urandom(8).hex()
    with _jobs_lock:
        for old in [k for k, j in _jobs.items() if time.time() - j["started"] > 6 * 3600]:
            del _jobs[old]
        _jobs[jid] = {"user": user, "rid": rid, "offset": offset, "state": "running", "started": time.time()}
    threading.Thread(target=_run_job, args=(jid, tmp, path, ctx, user), daemon=True).start()
    return jid


@app.get("/jobs/{jid}")
def job_status(request: Request, jid: str):
    user = _user_from(request)
    if not user:
        raise HTTPException(401, "sign in first")
    with _jobs_lock:
        job = dict(_jobs.get(jid) or {})
    if not job or job["user"] != user:
        raise HTTPException(404, "no such job")
    log = REPORTS / job["rid"] / "audit.jsonl"
    events = ui.parse_audit(log.read_text())[job["offset"]:] if log.exists() else []
    steps = list(dict.fromkeys(EVENT_STEP[e["event"]] for e in events if e.get("event") in EVENT_STEP))
    return JSONResponse({"state": job["state"], "steps": steps, "facts": _facts(events),
                         "report_url": job.get("report_url"), "error": job.get("error")},
                        headers={"Cache-Control": "no-store"})


def _facts(events: list[dict]) -> dict:
    """What the audit log already shows about this run, for the live view: the fingerprint, the
    working-copy check and each trained model's score as soon as it is recorded."""
    out: dict = {}
    for e in events:
        ev = e.get("event")
        if ev == "ingest":
            out.update(sha256=e.get("sha256"), size_bytes=e.get("size_bytes"), has_video=bool(e.get("has_video")),
                       has_audio=bool(e.get("has_audio")), duration_seconds=e.get("duration_seconds"))
        elif ev == "working_copy_created":
            out["working_copy_ok"] = bool(e.get("matches_original"))
        elif ev == "video_analysis" and e.get("video_score") is not None:
            out["video"] = {"score": e["video_score"], "frames": e.get("frames_scored")}
        elif ev == "audio_analysis" and e.get("audio_score") is not None:
            out["audio"] = {"score": e["audio_score"], "windows": e.get("windows_scored")}
    return out


@app.post("/analyze")
async def analyze_upload(request: Request, media: UploadFile = File(...), mode: str = "sync",
                         case_id: str = Form(""), requestor_name: str = Form(""),
                         requestor_organization: str = Form(""), request_date: str = Form(""),
                         request_purpose: str = Form(""), request_authority: str = Form(""),
                         submitter: str = Form(""), collection_method: str = Form(""),
                         date_collected: str = Form(""), organization: str = Form(""),
                         claimed_source: str = Form(""), claimed_time: str = Form(""),
                         claimed_conditions: str = Form(""), notes: str = Form("")):
    user = _user_from(request)
    if not user:
        raise HTTPException(401, "sign in first")
    if user == GUEST_USER:
        _guest_allowance(request)
    ext = Path(media.filename or "").suffix.lower()
    if ext not in ALLOWED:
        raise HTTPException(400, f"unsupported type {ext!r}; allowed: {sorted(ALLOWED)}")
    ctx = {k: v for k, v in dict(case_id=case_id, requestor_name=requestor_name,
           requestor_organization=requestor_organization, request_date=request_date,
           request_purpose=request_purpose, request_authority=request_authority, submitter=submitter,
           collection_method=collection_method, date_collected=date_collected, organization=organization,
           claimed_source=claimed_source, claimed_time=claimed_time, claimed_conditions=claimed_conditions,
           notes=notes).items() if v}
    # The upload is stored under a fixed name (never the client's); the name it was
    # submitted with is kept only as a label for the report.
    submitted = Path((media.filename or "").replace("\\", "/")).name[:200]
    if submitted:
        ctx["submitted_filename"] = submitted
    REPORTS.mkdir(parents=True, exist_ok=True)
    _purge()
    tmp = REPORTS / f"_upload_{os.urandom(6).hex()}"
    tmp.mkdir()
    path = tmp / ("upload" + ext)
    try:
        size = 0
        with open(path, "wb") as fh:
            while chunk := await media.read(1 << 20):
                size += len(chunk)
                if size > MAX_BYTES:
                    raise HTTPException(413, f"file larger than {MAX_BYTES // (1 << 20)} MB")
                fh.write(chunk)
        _audit("upload_received", user=user, size_bytes=size, ext=ext)
        if mode == "async":
            jid = await run_in_threadpool(_start_job, tmp, path, ctx, user)
            tmp = None  # the job owns the upload now and removes it when done
            return JSONResponse({"job": jid, "status_url": f"/jobs/{jid}"}, status_code=202)
        # analyze() is blocking; on the event loop it would stall every other
        # request (sign-in, report pages, health checks) until it finished.
        result = await run_in_threadpool(_analyze_one, path, ctx)
    finally:
        if tmp is not None:
            shutil.rmtree(tmp, ignore_errors=True)
    return RedirectResponse(f"/report/{_finish(result, user)}", status_code=303)


def _require(request: Request, rid: str) -> Path:
    if not _user_from(request):
        raise HTTPException(401, "sign in first")
    if not ID_RE.match(rid) or not (REPORTS / rid / "report.json").exists():
        raise HTTPException(404, "no such report")
    return REPORTS / rid


@app.get("/report/{rid}.json")
def report_json(request: Request, rid: str):
    return JSONResponse(json.loads((_require(request, rid) / "report.json").read_text()))


@app.get("/report/{rid}", response_class=HTMLResponse)
def report_view(request: Request, rid: str):
    d = _require(request, rid)
    report = json.loads((d / "report.json").read_text())
    pb = playback.find(d)
    crumbs = f"DeepTrace / Cases / <b>{html.escape(report.get('file', {}).get('filename') or rid)}</b>"
    return _html(report_html.render_page(report, rid, _banner(), header=ui.shell_open(_user_from(request), "reports",
                                                                                         crumbs),
                                         extra_css=ui.UI_CSS, footer=ui.shell_close(),
                                         head_extra=ui.THEME_JS + "<script src='/static/report.js' defer></script>",
                                         link=f"{PUBLIC_URL}/report/{rid}" if PUBLIC_URL else None,
                                         playback=({"url": f"/report/{rid}/media", "kind": pb["kind"],
                                                    "mime": pb["mime"], "converted": pb["converted"]}
                                                   if pb else None)))


@app.get("/report/{rid}/media")
def report_media(request: Request, rid: str):
    """The playback copy, with byte ranges so a phone can seek in it."""
    pb = playback.find(_require(request, rid))
    if not pb:
        raise HTTPException(404, "no playback copy")
    return FileResponse(pb["path"], media_type=pb["mime"],
                        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff",
                                 "Content-Disposition": "inline"})


VISUAL_RE = re.compile(r"^visuals/(frames/f\d{2}\.jpg|spectrogram\.png)$")


@app.get("/report/{rid}/visuals/{name:path}")
def report_visual(request: Request, rid: str, name: str):
    # Only the files the visuals step writes; the name is matched, never joined blindly.
    if not VISUAL_RE.match(f"visuals/{name}"):
        raise HTTPException(404, "no such image")
    path = _require(request, rid) / "visuals" / name
    if not path.is_file():
        raise HTTPException(404, "no such image")
    return FileResponse(path, headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff"})


@app.get("/report/{rid}/audit", response_class=HTMLResponse)
def report_audit(request: Request, rid: str):
    events = ui.parse_audit((_require(request, rid) / "audit.jsonl").read_text())
    return _html(ui.audit_page(_user_from(request), _banner(), rid, events))


@app.get("/report/{rid}/audit.jsonl", response_class=PlainTextResponse)
def report_audit_raw(request: Request, rid: str):
    return (_require(request, rid) / "audit.jsonl").read_text()


def _summary(d: Path) -> dict | None:
    try:
        r = json.loads((d / "report.json").read_text())
    except (OSError, ValueError):
        return None
    conf = r.get("confidence", {})
    case = (r.get("examination", {}).get("5.1_general", {}) or {}).get("case_identifier")
    return {"rid": d.name, "file": r.get("file", {}).get("filename"), "sha": r.get("file", {}).get("sha256", ""),
            "case": "" if case in (None, report_html.NP) else case, "band": conf.get("decision_band"),
            "score": conf.get("overall_score"),
            "date": (r.get("examination", {}).get("5.1_general", {}) or {}).get("report_date_utc", "")}


def _all_summaries() -> list[dict]:
    rows = [s for d in REPORTS.glob("*") if d.is_dir() and ID_RE.match(d.name) and (s := _summary(d))]
    return sorted(rows, key=lambda r: r["date"], reverse=True)


@app.get("/compare", response_class=HTMLResponse)
def compare(request: Request, r: list[str] = Query(default=[])):
    user = _user_from(request)
    if not user:
        return _login_form()
    # Only report ids that exist; anything else is dropped, never joined into a path.
    picked = [x for x in r if ID_RE.match(x) and (REPORTS / x / "report.json").exists()][:2]
    reports = ([json.loads((REPORTS / x / "report.json").read_text()) for x in picked]
               if len(picked) == 2 else None)
    return _html(ui.compare_page(user, _banner(), _all_summaries(), picked, reports))


@app.get("/about", response_class=HTMLResponse)
def about(request: Request):
    return _html(ui.about_page(_user_from(request), _banner(), report._validation_summary()))


@app.get("/reports", response_class=HTMLResponse)
def reports(request: Request, q: str = ""):
    user = _user_from(request)
    if not user:
        return _login_form()
    rows = _all_summaries()
    needle = q.strip().lower()
    if needle:
        rows = [r for r in rows if needle in " ".join(str(r[k]) for k in ("case", "file", "sha", "rid")).lower()]
    return _html(ui.reports_page(user, _banner(), rows, q))
