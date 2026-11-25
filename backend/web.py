"""DeepTrace web service (Week 6): login, upload, report retrieval.

Environment:
  DEEPTRACE_USERS            JSON {"user": "pbkdf2$iterations$salt_hex$hash_hex"}  (required)
  DEEPTRACE_SESSION_SECRET   random string for signing session cookies (required)
  DEEPTRACE_REPORTS          report directory (default ./reports)
  DEEPTRACE_MAX_MB           max upload size, default 200
  DEEPTRACE_RETENTION_HOURS  demo mode only: reports older than this are deleted, default 24
  DEEPTRACE_DEMO             "1" shows the no-real-case-media banner and deletes the working copy
  DEEPTRACE_COOKIE_SECURE    "0" only for local http testing; default "1"
  DEEPTRACE_ORIGIN_SECRET    if set, requests must carry a matching X-Origin-Verify header (CloudFront)

Not a production system. It has one login realm, no per-user case separation and no
malware scanning. See docs/aws-deployment-design.md for what a DPS deployment would add.
"""
from __future__ import annotations

import functools
import hashlib
import hmac
import html
import json
import os
import re
import shutil
import threading
import time
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse

from . import report_html
from .ingest import AuditLog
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


PAGE = """<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>DeepTrace</title><style>
body{{font:16px/1.5 system-ui,sans-serif;max-width:46rem;margin:2rem auto;padding:0 1rem;color:#1a1a1a}}
.banner{{background:#fff3cd;border:1px solid #e0b800;padding:.6rem .9rem;border-radius:6px}}
label{{display:block;margin:.5rem 0 .1rem;font-weight:600}} input,textarea{{width:100%;padding:.4rem;box-sizing:border-box}}
button{{margin-top:1rem;padding:.6rem 1.2rem}} pre{{white-space:pre-wrap;background:#f6f6f6;padding:1rem;border-radius:6px;overflow-x:auto}}
details{{margin:.6rem 0}}</style></head><body><h1>DeepTrace</h1>{banner}{body}</body></html>"""
BANNER = ('<p class="banner"><b>Demonstration system.</b> Do not upload DPS data or real case media. '
          'Scores are not validated for forensic use and are not a verdict. Uploads are deleted after analysis; '
          'reports are deleted after 24 hours.</p>')


def _html(doc: str) -> HTMLResponse:
    return HTMLResponse(doc, headers={"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
                                      "Content-Security-Policy": "default-src 'self'; style-src 'unsafe-inline'",
                                      "X-Frame-Options": "DENY", "Referrer-Policy": "no-referrer"})


def _page(body: str) -> HTMLResponse:
    return _html(PAGE.format(banner=BANNER if DEMO else "", body=body))


def _login_form(msg: str = "") -> HTMLResponse:
    return _page(f"<p>{html.escape(msg)}</p><form method='post' action='/login'>"
                 "<label>User <input name='username' autocomplete='username' required></label>"
                 "<label>Password <input type='password' name='password' autocomplete='current-password' required></label>"
                 "<button>Sign in</button></form>")


@app.get("/healthz")
def healthz():
    return PlainTextResponse("ok")


@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    if not _user_from(request):
        return _login_form()
    fields = "".join(f"<label>{html.escape(f.replace('_', ' ').title())}<input name='{f}'></label>"
                     for f in CONTEXT_FIELDS if f != "notes")
    return _page("<p>Upload audio or video (MP4, MOV, AVI, MP3, WAV, M4A).</p>"
                 "<form method='post' action='/analyze' enctype='multipart/form-data'>"
                 "<label>Media file<input type='file' name='media' required></label>"
                 f"{fields}<label>Notes<textarea name='notes'></textarea></label>"
                 "<button>Analyse</button></form><form method='post' action='/logout'><button>Sign out</button></form>")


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


@app.post("/logout")
def logout():
    r = RedirectResponse("/", status_code=303)
    r.delete_cookie("dt_session")
    return r


def _analyze_one(path: Path, ctx: dict) -> dict:
    # One analysis at a time: the models are large and share one cache.
    with _lock:
        return analyze(path, ctx, REPORTS)


@app.post("/analyze")
async def analyze_upload(request: Request, media: UploadFile = File(...),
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
    ext = Path(media.filename or "").suffix.lower()
    if ext not in ALLOWED:
        raise HTTPException(400, f"unsupported type {ext!r}; allowed: {sorted(ALLOWED)}")
    ctx = {k: v for k, v in dict(case_id=case_id, requestor_name=requestor_name,
           requestor_organization=requestor_organization, request_date=request_date,
           request_purpose=request_purpose, request_authority=request_authority, submitter=submitter,
           collection_method=collection_method, date_collected=date_collected, organization=organization,
           claimed_source=claimed_source, claimed_time=claimed_time, claimed_conditions=claimed_conditions,
           notes=notes).items() if v}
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
        # analyze() is blocking; on the event loop it would stall every other
        # request (sign-in, report pages, health checks) until it finished.
        result = await run_in_threadpool(_analyze_one, path, ctx)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    rid = Path(result["files"]["report_json"]).parent.name
    if DEMO:
        shutil.rmtree(REPORTS / rid / "working_copy", ignore_errors=True)
        _audit("working_copy_deleted_demo_mode", report_id=rid)
    _audit("analysis_done", user=user, report_id=rid)
    return RedirectResponse(f"/report/{rid}", status_code=303)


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
    report = json.loads((_require(request, rid) / "report.json").read_text())
    return _html(report_html.render_page(report, rid, BANNER if DEMO else ""))


@app.get("/report/{rid}/audit", response_class=PlainTextResponse)
def report_audit(request: Request, rid: str):
    return (_require(request, rid) / "audit.jsonl").read_text()
