"""Run one shell command on the demo instance through SSM and print its output.
Usage: python deploy/ssm_run.py "systemctl is-active deeptrace" """
import json, sys, tempfile, time
from pathlib import Path
import boto3

S = boto3.Session(profile_name="deeptrace", region_name="us-east-1")
ssm = S.client("ssm")
state = Path(tempfile.gettempdir()) / "deeptrace_demo_state.json"
if state.exists():
    iid = json.loads(state.read_text())["instance"]
else:  # not the machine that ran `up`: the one running instance tagged deeptrace-demo
    running = [i["InstanceId"] for r in S.client("ec2").describe_instances(Filters=[
        {"Name": "tag:Name", "Values": ["deeptrace-demo"]}, {"Name": "instance-state-name", "Values": ["running"]}])[
        "Reservations"] for i in r["Instances"]]
    assert len(running) == 1, f"running demo instances: {running}"
    iid = running[0]
cid = ssm.send_command(InstanceIds=[iid], DocumentName="AWS-RunShellScript",
                       Parameters={"commands": [sys.argv[1]]})["Command"]["CommandId"]
for _ in range(30):
    time.sleep(2)
    try:
        r = ssm.get_command_invocation(CommandId=cid, InstanceId=iid)
    except Exception:
        continue
    if r["Status"] not in ("Pending", "InProgress"):
        break
out = (r["StandardOutputContent"] + r["StandardErrorContent"]).encode("ascii", "replace").decode()
print(r["Status"]); print(out[-3000:])
