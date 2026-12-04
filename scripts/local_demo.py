"""The demo on this laptop: the seven demo reports, copied from the live demo, served on localhost.

Uses:
- Practise the walkthrough.
- A backup if the venue network fails: every report, video, frame and audit log works offline.

New uploads need the models, which run on the AWS server, so do live uploads on the live demo.

  python scripts/local_demo.py fetch --url https://<demo domain> --user sameen --password-file ~/.deeptrace_demo_password
  python scripts/local_demo.py serve --password-file ~/.deeptrace_demo_password      # http://127.0.0.1:8000

`fetch` signs in to the live demo and copies each demo report into reports/ (git ignores it):
report.json, the audit log, the frames or spectrogram, and the copy of the file the report page plays.
`serve` signs you in locally with the same username and password. The password is never printed.
"""
from __future__ import annotations

import argparse
import json
import os
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
REPORTS = ROOT / "reports"
DEMO_IDS = ["05cab4531eb6", "fe333d3eac4d", "3d66fc2faa23", "5260d2eafad0",
            "9daef4114db4", "68b1efb39a61", "fa8314098f25"]  # DEMO-01 to DEMO-07 (ids are file fingerprints)
EXT = {"video/mp4": ".mp4", "audio/wav": ".wav", "audio/mpeg": ".mp3", "audio/mp4": ".m4a"}


def fetch(url: str, user: str, password_file: str) -> None:
    import httpx
    c = httpx.Client(base_url=url.rstrip("/"), follow_redirects=False, timeout=120)
    r = c.post("/login", data={"username": user, "password": Path(password_file).expanduser().read_text().strip()},
               headers={"Origin": url.rstrip("/")})
    if r.status_code != 303:
        raise SystemExit(f"sign-in failed ({r.status_code})")
    for rid in DEMO_IDS:
        got = c.get(f"/report/{rid}.json")
        if got.status_code != 200:
            print(rid, "not on the live demo (run the demo check there first)")
            continue
        rep, d = got.json(), REPORTS / rid
        d.mkdir(parents=True, exist_ok=True)
        (d / "report.json").write_text(json.dumps(rep, indent=2))
        audit = c.get(f"/report/{rid}/audit.jsonl").text
        (d / "audit.jsonl").write_text(audit)
        v = rep.get("visuals") or {}
        for f in [x["file"] for x in v.get("frames") or []] + ([v["spectrogram"]["file"]] if v.get("spectrogram") else []):
            (d / f).parent.mkdir(parents=True, exist_ok=True)
            (d / f).write_bytes(c.get(f"/report/{rid}/{f}").content)
        m = c.get(f"/report/{rid}/media")
        if m.status_code == 200:
            mime = m.headers["content-type"].split(";")[0]
            name = "playback" + EXT[mime]
            (d / "playback").mkdir(exist_ok=True)
            (d / "playback" / name).write_bytes(m.content)
            made = [json.loads(x) for x in audit.splitlines() if '"playback_copy_created"' in x]
            (d / "playback" / "playback.json").write_text(json.dumps(
                {"file": name, "kind": "video" if mime.startswith("video") else "audio", "mime": mime,
                 "converted": bool(made and made[-1].get("converted")), "sha256": made[-1]["sha256"] if made else None}))
        print(rid, rep["examination"]["5.1_general"].get("case_identifier"), rep["confidence"]["overall_score"])


def serve(user: str, password_file: str, port: int) -> None:
    from backend.web import hash_password
    os.environ.update(
        DEEPTRACE_USERS=json.dumps({user: hash_password(Path(password_file).expanduser().read_text().strip())}),
        DEEPTRACE_SESSION_SECRET=secrets.token_hex(32), DEEPTRACE_COOKIE_SECURE="0", DEEPTRACE_DEMO="1",
        DEEPTRACE_RETENTION_HOURS="100000",  # keep the copied reports; the live demo deletes after 24 h
        DEEPTRACE_REPORTS=str(REPORTS))
    import uvicorn
    print(f"DeepTrace on http://127.0.0.1:{port}  (sign in as {user})")
    uvicorn.run("backend.web:app", host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    f, s = sub.add_parser("fetch"), sub.add_parser("serve")
    f.add_argument("--url", required=True)
    s.add_argument("--port", type=int, default=8000)
    for p in (f, s):
        p.add_argument("--user", default="sameen")
        p.add_argument("--password-file", default="~/.deeptrace_demo_password")
    a = ap.parse_args()
    if a.cmd == "fetch":
        fetch(a.url, a.user, a.password_file)
    else:
        serve(a.user, a.password_file, a.port)
