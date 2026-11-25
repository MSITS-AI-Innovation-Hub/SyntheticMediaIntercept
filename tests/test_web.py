"""Upload-to-report test of the web service (login, upload, report, audit, deletion).
Run: python tests/test_web.py   (needs ffmpeg on PATH; uses a synthetic ffmpeg clip)"""
import json, os, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
tmp = Path(tempfile.mkdtemp())
os.environ.update(DEEPTRACE_REPORTS=str(tmp / "reports"), DEEPTRACE_SESSION_SECRET="test-secret",
                  DEEPTRACE_COOKIE_SECURE="0", DEEPTRACE_DEMO="1", DEEPTRACE_MAX_MB="5")
from backend.web import app, hash_password  # noqa: E402
os.environ["DEEPTRACE_USERS"] = json.dumps({"tester": hash_password("correct horse", 1000)})
from fastapi.testclient import TestClient  # noqa: E402

c = TestClient(app, follow_redirects=False)
clip = tmp / "t.mp4"
subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=duration=2:size=160x120:rate=10",
                "-f", "lavfi", "-i", "sine=frequency=330:duration=2", "-shortest", str(clip)], check=True)

assert c.get("/").status_code == 200 and "Sign in" in c.get("/").text
assert c.post("/analyze", files={"media": ("t.mp4", clip.read_bytes())}).status_code == 401, "upload without login"
assert "failed" in c.post("/login", data={"username": "tester", "password": "wrong"}).text
r = c.post("/login", data={"username": "tester", "password": "correct horse"})
assert r.status_code == 303
c.cookies.set("dt_session", r.cookies["dt_session"])
assert c.post("/analyze", files={"media": ("x.exe", b"MZ")}).status_code == 400, "bad extension"
assert c.post("/analyze", files={"media": ("big.mp4", b"0" * (6 * 1024 * 1024))}).status_code == 413, "size limit"
r = c.post("/analyze", files={"media": ("t.mp4", clip.read_bytes())}, data={"case_id": "WEB-TEST"})
assert r.status_code == 303, r.text
rid = r.headers["location"].rsplit("/", 1)[1]
page = c.get(f"/report/{rid}")
assert page.status_code == 200 and "Tier 1" in page.text and "WEB-TEST" in page.text
rep = c.get(f"/report/{rid}.json").json()
assert rep["report_version"] == "3.0" and rep["examination"]["5.1_general"]["case_identifier"] == "WEB-TEST"
assert "ingest" in c.get(f"/report/{rid}/audit").text
assert not (Path(os.environ["DEEPTRACE_REPORTS"]) / rid / "working_copy").exists(), "demo mode keeps no working copy"
assert c.get("/report/../../etc/passwd").status_code in (404, 422)
c2 = TestClient(app, follow_redirects=False)
assert c2.get(f"/report/{rid}").status_code == 401, "report without login"
print("web test passed; report", rid, "score", rep["confidence"]["overall_score"], rep["confidence"]["decision_band"])
