"""Smoke test of the live demo: login, upload, report, plus negative checks.
Usage: python deploy/demo_smoke.py <password> <media-file>"""
import json, socket, sys, tempfile, time
from pathlib import Path
import boto3, httpx

st = json.loads((Path(tempfile.gettempdir()) / "deeptrace_demo_state.json").read_text())
base = "https://" + st["domain"]
pw, media = sys.argv[1], Path(sys.argv[2])
c = httpx.Client(base_url=base, follow_redirects=False, timeout=120)
print("healthz", c.get("/healthz").status_code)
print("upload without login ->", c.post("/analyze", files={"media": (media.name, media.read_bytes())}).status_code, "(expect 401)")
print("wrong password page shows failure:", "failed" in c.post("/login", data={"username": "demo", "password": "nope"}).text)
r = c.post("/login", data={"username": "demo", "password": pw})
print("login ->", r.status_code, "(expect 303)")
c.cookies.set("dt_session", r.cookies["dt_session"])
t = time.time()
r = c.post("/analyze", files={"media": (media.name, media.read_bytes())}, data={"case_id": "DEMO-SMOKE"})
print("analyze ->", r.status_code, f"{time.time() - t:.1f}s", r.headers.get("location"))
rid = r.headers["location"].rsplit("/", 1)[1]
rep = c.get(f"/report/{rid}.json").json()
print("modules", rep["modules_used"], "| score", rep["confidence"]["overall_score"], rep["confidence"]["decision_band"],
      "|", rep["confidence"]["calibration_status"])
print("report version", rep["report_version"], "| incomplete fields", len(rep["incomplete_required_fields"]))
# direct access to the instance must fail (security group allows CloudFront only)
ec2 = boto3.Session(profile_name="deeptrace", region_name="us-east-1").client("ec2")
ip = ec2.describe_instances(InstanceIds=[st["instance"]])["Reservations"][0]["Instances"][0]["PublicIpAddress"]
s = socket.socket(); s.settimeout(6)
try:
    s.connect((ip, 8000)); print("DIRECT ACCESS OPEN (bad)")
except Exception as e:
    print("direct access to instance :8000 blocked:", type(e).__name__)
