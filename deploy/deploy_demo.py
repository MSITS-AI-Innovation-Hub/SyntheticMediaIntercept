"""Deploy (or destroy) the DeepTrace demo on AWS. DEMONSTRATION ONLY: no DPS or real case media.

Architecture (see docs/aws-deployment-design.md):
  viewer --HTTPS--> CloudFront (default cert) --HTTP :8000--> EC2 (c6i.xlarge, IMDSv2, encrypted EBS, no SSH)
  * EC2 security group allows :8000 only from the CloudFront origin-facing prefix list.
  * The app also requires an X-Origin-Verify header that only the distribution adds.
  * The app requires a login; credentials live in SSM Parameter Store (SecureString).
  * Management is through SSM Session Manager (no inbound ports, no key pair).
  * Uploads are deleted after analysis, reports after 24 h. CloudTrail is the account's Control Tower trail.

Usage: python deploy/deploy_demo.py up --user NAME --password-file FILE | update | status
       python deploy/deploy_demo.py retire --instance ID --distribution ID | down
  up creates a demo whose only login is NAME with the password in FILE (read, hashed, never
    printed). Create FILE yourself, e.g. in a terminal:
      read -s P && printf '%s' "$P" > ~/.deeptrace_demo_password && chmod 600 ~/.deeptrace_demo_password
  update ships the current code to the running demo (same instance, CloudFront address and
    login), downloads the pinned models, restarts the service and runs a smoke test.
    --guest-code-file FILE --guest-until 2026-12-05T06:00:00Z also turns on the guest link
    /guest/<code> (for a QR code) until that UTC time; FILE holds the code, at least 16 letters
    or digits. --public-url sets the address printed on report covers when this machine did
    not run `up`.
  retire disables a named old CloudFront distribution and terminates a named old instance,
    leaving everything else (including the current demo's settings) alone.
Needs AWS profile `deeptrace` and the network file %TEMP%/net.txt ("vpc subnet sg"), subnet2.txt for a 2nd AZ.
"""
import io, json, os, re, secrets, sys, tarfile, tempfile, time
from pathlib import Path
import boto3

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
S = boto3.Session(profile_name="deeptrace", region_name="us-east-1")
ec2, iam, ssm, s3, cf = (S.client(x) for x in ("ec2", "iam", "ssm", "s3", "cloudfront"))
BUCKET = os.environ.get("DEEPTRACE_ARTIFACTS_BUCKET") or \
    f"deeptrace-{S.client('sts').get_caller_identity()['Account']}-artifacts"
NAME = "deeptrace-demo"
TMP = Path(tempfile.gettempdir())
STATE = TMP / "deeptrace_demo_state.json"


def state():
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def save(**kw):
    s = state(); s.update(kw); STATE.write_text(json.dumps(s, indent=1))


def build_tar():
    keep = ["backend", "models/clip_ml_head.npz", "models/clip_ml_head.cfg.json",
            "models/face_detection_yunet_2023mar.onnx", "models/audio_w2v2_head.npz",
            "models/audio_w2v2_head.cfg.json", "models/registry.json", "scripts/deeptrace_face.py",
            "scripts/dt_common.py", "scripts/audio_asvspoof.py", "docs/benchmarks/validation_summary.json",
            "docs/benchmarks/post_freeze_results.json", "docs/benchmarks/audio_v21_validation.json"]
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as t:
        for k in keep:
            t.add(ROOT / k, arcname=k, filter=lambda ti: None if "__pycache__" in ti.name or ti.name.endswith(".pyc") else ti)
    return buf.getvalue()


USERDATA = r"""#!/bin/bash
exec > /var/log/deeptrace-bootstrap.log 2>&1
set -ex
export DEBIAN_FRONTEND=noninteractive
apt-get update -y && apt-get install -y python3-venv python3-pip ffmpeg unzip curl
useradd -r -m -d /opt/deeptrace deeptrace || true
python3 -m venv /opt/deeptrace/venv
/opt/deeptrace/venv/bin/pip install -q --upgrade pip
/opt/deeptrace/venv/bin/pip install -q torch --index-url https://download.pytorch.org/whl/cpu
/opt/deeptrace/venv/bin/pip install -q transformers numpy scipy opencv-python-headless fastapi "uvicorn[standard]" python-multipart pydantic boto3 "segno>=1.5,<2"
/opt/deeptrace/venv/bin/python - <<'PY'
import boto3
boto3.client("s3", region_name="us-east-1").download_file("__BUCKET__", "demo/app.tar.gz", "/tmp/app.tar.gz")
PY
tar xzf /tmp/app.tar.gz -C /opt/deeptrace
mkdir -p /var/lib/deeptrace/reports /opt/deeptrace/hf
/opt/deeptrace/venv/bin/python - <<'PY'
import boto3
ssm = boto3.client("ssm", region_name="us-east-1")
g = lambda n: ssm.get_parameter(Name="/deeptrace/demo/" + n, WithDecryption=True)["Parameter"]["Value"]
open("/etc/deeptrace.env", "w").write(
    "DEEPTRACE_USERS='%s'\nDEEPTRACE_SESSION_SECRET=%s\nDEEPTRACE_ORIGIN_SECRET=%s\n"
    "DEEPTRACE_REPORTS=/var/lib/deeptrace/reports\nDEEPTRACE_DEMO=1\nDEEPTRACE_MAX_MB=100\n"
    "DEEPTRACE_RETENTION_HOURS=24\nHF_HOME=/opt/deeptrace/hf\nPYTHONPATH=/opt/deeptrace\n"
    % (g("users"), g("session_secret"), g("origin_secret")))
PY
chmod 600 /etc/deeptrace.env
HF_HOME=/opt/deeptrace/hf /opt/deeptrace/venv/bin/python -c "
from transformers import AutoModel, CLIPModel
AutoModel.from_pretrained('facebook/wav2vec2-xls-r-300m', revision='1a640f32ac3e39899438a2931f9924c02f080a54')
CLIPModel.from_pretrained('openai/clip-vit-large-patch14', revision='32bd64288804d66eefd0ccbe215aa642df71cc41')"
chown -R deeptrace:deeptrace /opt/deeptrace /var/lib/deeptrace
cat > /etc/systemd/system/deeptrace.service <<'UNIT'
[Unit]
Description=DeepTrace demo
After=network-online.target
[Service]
User=deeptrace
WorkingDirectory=/opt/deeptrace
EnvironmentFile=/etc/deeptrace.env
ExecStart=/opt/deeptrace/venv/bin/uvicorn backend.web:app --host 0.0.0.0 --port 8000
Restart=always
NoNewPrivileges=true
PrivateTmp=true
[Install]
WantedBy=multi-user.target
UNIT
systemctl daemon-reload && systemctl enable --now deeptrace
echo BOOTSTRAP_DONE
"""


def _network() -> tuple[str, list[str]]:
    """The VPC and public subnets in every zone (the demo needs a public address)."""
    subnets = [x for x in ec2.describe_subnets()["Subnets"] if x["MapPublicIpOnLaunch"]]
    vpc = subnets[0]["VpcId"]
    return vpc, [x["SubnetId"] for x in sorted(subnets, key=lambda x: x["AvailabilityZone"]) if x["VpcId"] == vpc]


def up(user: str, password_file: str):
    from backend.web import hash_password
    pw = Path(password_file).expanduser().read_text().strip()
    if len(pw) < 12:
        sys.exit("use a password of at least 12 characters")
    vpc, subnets = _network()
    origin = secrets.token_urlsafe(32)
    for n, v in (("users", json.dumps({user: hash_password(pw)})), ("session_secret", secrets.token_urlsafe(32)),
                 ("origin_secret", origin)):
        ssm.put_parameter(Name=f"/deeptrace/demo/{n}", Value=v, Type="SecureString", Overwrite=True)
    s3.put_object(Bucket=BUCKET, Key="demo/app.tar.gz", Body=build_tar(), ServerSideEncryption="AES256")
    trust = {"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Principal": {"Service": "ec2.amazonaws.com"}, "Action": "sts:AssumeRole"}]}
    try:
        iam.create_role(RoleName=NAME, AssumeRolePolicyDocument=json.dumps(trust))
    except iam.exceptions.EntityAlreadyExistsException:
        pass
    iam.attach_role_policy(RoleName=NAME, PolicyArn="arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore")
    pol = {"Version": "2012-10-17", "Statement": [
        {"Effect": "Allow", "Action": "s3:GetObject", "Resource": f"arn:aws:s3:::{BUCKET}/demo/*"},
        {"Effect": "Allow", "Action": "ssm:GetParameter", "Resource": "arn:aws:ssm:us-east-1:*:parameter/deeptrace/demo/*"}]}
    iam.put_role_policy(RoleName=NAME, PolicyName="deeptrace-demo-read", PolicyDocument=json.dumps(pol))
    try:
        iam.create_instance_profile(InstanceProfileName=NAME)
        iam.add_role_to_instance_profile(InstanceProfileName=NAME, RoleName=NAME)
    except iam.exceptions.EntityAlreadyExistsException:
        pass
    time.sleep(12)
    pl = ec2.describe_managed_prefix_lists(Filters=[{"Name": "prefix-list-name", "Values": ["com.amazonaws.global.cloudfront.origin-facing"]}])["PrefixLists"][0]["PrefixListId"]
    sg = ec2.create_security_group(GroupName=f"{NAME}-sg-{int(time.time())}", Description="DeepTrace demo: CloudFront only", VpcId=vpc)["GroupId"]
    ec2.authorize_security_group_ingress(GroupId=sg, IpPermissions=[{"IpProtocol": "tcp", "FromPort": 8000, "ToPort": 8000,
                                         "PrefixListIds": [{"PrefixListId": pl, "Description": "CloudFront origin-facing"}]}])
    save(sg=sg)
    ami = ssm.get_parameter(Name="/aws/service/canonical/ubuntu/server/22.04/stable/current/amd64/hvm/ebs-gp2/ami-id")["Parameter"]["Value"]
    iid = None
    for sn in subnets:
        try:
            r = ec2.run_instances(
                ImageId=ami, InstanceType="c6i.xlarge", MinCount=1, MaxCount=1,
                IamInstanceProfile={"Name": NAME}, UserData=USERDATA.replace("__BUCKET__", BUCKET),
                BlockDeviceMappings=[{"DeviceName": "/dev/sda1", "Ebs": {"VolumeSize": 40, "VolumeType": "gp3", "Encrypted": True, "DeleteOnTermination": True}}],
                MetadataOptions={"HttpTokens": "required", "HttpEndpoint": "enabled"},
                NetworkInterfaces=[{"DeviceIndex": 0, "SubnetId": sn, "Groups": [sg], "AssociatePublicIpAddress": True}],
                TagSpecifications=[{"ResourceType": "instance", "Tags": [{"Key": "Name", "Value": NAME}]}])
            iid = r["Instances"][0]["InstanceId"]; break
        except Exception as e:
            print("launch failed in", sn, str(e)[:200])
    assert iid, "no instance launched"
    save(instance=iid)
    ec2.get_waiter("instance_running").wait(InstanceIds=[iid])
    dns = ec2.describe_instances(InstanceIds=[iid])["Reservations"][0]["Instances"][0]["PublicDnsName"]
    cfg = {"CallerReference": f"{NAME}-{int(time.time())}", "Comment": "DeepTrace demo (no real case media)", "Enabled": True,
           "Origins": {"Quantity": 1, "Items": [{"Id": "ec2", "DomainName": dns,
               "CustomHeaders": {"Quantity": 1, "Items": [{"HeaderName": "X-Origin-Verify", "HeaderValue": origin}]},
               "CustomOriginConfig": {"HTTPPort": 8000, "HTTPSPort": 443, "OriginProtocolPolicy": "http-only",
                                      "OriginReadTimeout": 60, "OriginKeepaliveTimeout": 5}}]},
           "DefaultCacheBehavior": {"TargetOriginId": "ec2", "ViewerProtocolPolicy": "redirect-to-https",
               "AllowedMethods": {"Quantity": 7, "Items": ["GET", "HEAD", "OPTIONS", "PUT", "POST", "PATCH", "DELETE"],
                                  "CachedMethods": {"Quantity": 2, "Items": ["GET", "HEAD"]}},
               "CachePolicyId": "4135ea2d-6df8-44a3-9df3-4b5a84be39ad",
               "OriginRequestPolicyId": "b689b0a8-53d0-40ab-baf2-68738e2966ac", "Compress": True},
           "PriceClass": "PriceClass_100", "HttpVersion": "http2"}
    d = cf.create_distribution(DistributionConfig=cfg)["Distribution"]
    save(distribution=d["Id"], domain=d["DomainName"])
    print("distribution", d["Id"], "https://" + d["DomainName"])
    print("login user:", user, "(password: the one in", password_file + "; not printed)")
    print("Bootstrap takes about 10 minutes; check with: python deploy/deploy_demo.py status")


UPDATE_SCRIPT = r"""set -e
cd /tmp
/opt/deeptrace/venv/bin/python -c "import boto3; boto3.client('s3', region_name='us-east-1').download_file('__BUCKET__', 'demo/app.tar.gz', '/tmp/app.tar.gz')"
# Stage and compile with the server's own Python before touching the running code.
rm -rf /tmp/dt_new && mkdir /tmp/dt_new && tar xzf /tmp/app.tar.gz -C /tmp/dt_new
/opt/deeptrace/venv/bin/python -m compileall -q /tmp/dt_new/backend /tmp/dt_new/scripts || { echo "COMPILE_FAILED: live code left as it was"; exit 1; }
rm -rf /opt/deeptrace/backend /opt/deeptrace/models /opt/deeptrace/scripts /opt/deeptrace/docs
cp -a /tmp/dt_new/. /opt/deeptrace/
# QR codes on report covers, and the public address they point to (idempotent).
/opt/deeptrace/venv/bin/pip install -q "segno>=1.5,<2" || echo "segno not installed: covers print without a QR code"
if [ -n "__PUBLIC_URL__" ]; then
  sed -i '/^DEEPTRACE_PUBLIC_URL=/d' /etc/deeptrace.env && echo "DEEPTRACE_PUBLIC_URL=__PUBLIC_URL__" >> /etc/deeptrace.env
fi
# The guest link behind the Showcase QR code, when asked for (idempotent).
if [ -n "__GUEST_CODE__" ]; then
  sed -i '/^DEEPTRACE_GUEST_CODE=/d;/^DEEPTRACE_GUEST_UNTIL=/d' /etc/deeptrace.env
  printf 'DEEPTRACE_GUEST_CODE=%s\nDEEPTRACE_GUEST_UNTIL=%s\n' "__GUEST_CODE__" "__GUEST_UNTIL__" >> /etc/deeptrace.env
fi
export HF_HOME=/opt/deeptrace/hf PYTHONPATH=/opt/deeptrace
/opt/deeptrace/venv/bin/python -c "
from transformers import AutoModel, CLIPModel
AutoModel.from_pretrained('facebook/wav2vec2-xls-r-300m', revision='1a640f32ac3e39899438a2931f9924c02f080a54')
CLIPModel.from_pretrained('openai/clip-vit-large-patch14', revision='32bd64288804d66eefd0ccbe215aa642df71cc41')"
ffmpeg -v error -y -f lavfi -i 'sine=frequency=330:duration=6' /tmp/smoke.wav
/opt/deeptrace/venv/bin/python -c "
import tempfile
from backend import web
from backend.pipeline import analyze
r = analyze('/tmp/smoke.wav', {}, tempfile.mkdtemp())
assert r['modules_used'][1] == 'audio_w2v2', r['modules_used']
print('SMOKE', r['modules_used'], r['confidence']['decision_band'], r['model_versions']['report'])"
chown -R deeptrace:deeptrace /opt/deeptrace
systemctl reset-failed deeptrace || true
systemctl restart deeptrace
for i in $(seq 1 60); do curl -sf localhost:8000/healthz >/dev/null && break; sleep 2; done
curl -sf localhost:8000/healthz >/dev/null || { echo "HEALTHCHECK_FAILED"; journalctl -u deeptrace --no-pager -n 20; exit 1; }
echo UPDATE_DONE
"""


def _guest_settings(code_file: str | None, until: str | None) -> tuple[str, str]:
    """The guest code and expiry, checked here so nothing odd reaches the server's shell."""
    if not code_file and not until:
        return "", ""
    if not (code_file and until):
        raise SystemExit("--guest-code-file and --guest-until go together")
    code = Path(code_file).expanduser().read_text().strip()
    if not re.fullmatch(r"[A-Za-z0-9]{16,128}", code):
        raise SystemExit("the guest code must be 16 to 128 letters or digits")
    if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", until):
        raise SystemExit("--guest-until must look like 2026-12-05T06:00:00Z")
    return code, until


def update(guest_code_file: str | None = None, guest_until: str | None = None, public_url: str | None = None):
    """Ship the current code to the running demo; the address and login stay the same."""
    guest_code, guest_until = _guest_settings(guest_code_file, guest_until)
    if public_url and not re.fullmatch(r"https://[A-Za-z0-9.-]+", public_url):
        raise SystemExit("--public-url must look like https://example.cloudfront.net")
    url = public_url or (f"https://{state()['domain']}" if state().get("domain") else "")
    running = [i["InstanceId"] for r in ec2.describe_instances(Filters=[
        {"Name": "tag:Name", "Values": [NAME]}, {"Name": "instance-state-name", "Values": ["running"]}])["Reservations"]
        for i in r["Instances"]]
    iid = state().get("instance") if state().get("instance") in running else None
    if iid is None:
        assert len(running) == 1, f"running demo instances {running}: run from the machine that ran `up`"
        iid = running[0]
    s3.put_object(Bucket=BUCKET, Key="demo/app.tar.gz", Body=build_tar(), ServerSideEncryption="AES256")
    cid = ssm.send_command(InstanceIds=[iid], DocumentName="AWS-RunShellScript", TimeoutSeconds=600,
                           Parameters={"commands": [UPDATE_SCRIPT.replace("__BUCKET__", BUCKET).replace(
                               "__PUBLIC_URL__", url).replace("__GUEST_CODE__", guest_code).replace(
                               "__GUEST_UNTIL__", guest_until)],
                                       "executionTimeout": ["3600"]})["Command"]["CommandId"]
    print("update sent to", iid, "command", cid)
    while True:
        time.sleep(15)
        try:
            r = ssm.get_command_invocation(CommandId=cid, InstanceId=iid)
        except ssm.exceptions.InvocationDoesNotExist:
            continue
        if r["Status"] not in ("Pending", "InProgress", "Delayed"):
            break
    print(r["Status"])
    print((r["StandardOutputContent"] + r["StandardErrorContent"])[-2500:])


def status():
    s = state()
    print(json.dumps(s, indent=1))
    if s.get("instance"):
        print("instance state:", ec2.describe_instances(InstanceIds=[s["instance"]])["Reservations"][0]["Instances"][0]["State"]["Name"])
    if s.get("distribution"):
        print("distribution status:", cf.get_distribution(Id=s["distribution"])["Distribution"]["Status"])


def retire(instance: str, distribution: str):
    """Take down one old demo by ID; the current demo's settings are untouched."""
    cfg = cf.get_distribution_config(Id=distribution)
    c = cfg["DistributionConfig"]
    if c["Enabled"]:
        c["Enabled"] = False
        cf.update_distribution(Id=distribution, DistributionConfig=c, IfMatch=cfg["ETag"])
        print("distribution", distribution, "disabled; it can be deleted once its status is Deployed")
    elif cf.get_distribution(Id=distribution)["Distribution"]["Status"] == "Deployed":
        cf.delete_distribution(Id=distribution, IfMatch=cf.get_distribution_config(Id=distribution)["ETag"])
        print("distribution", distribution, "deleted")
    else:
        print("distribution", distribution, "still disabling; run retire again later to delete it")
    inst = ec2.describe_instances(InstanceIds=[instance])["Reservations"][0]["Instances"][0]
    if inst["State"]["Name"] != "terminated":
        ec2.terminate_instances(InstanceIds=[instance])
        ec2.get_waiter("instance_terminated").wait(InstanceIds=[instance])
        print("instance", instance, "terminated")
    for g in inst.get("SecurityGroups", []):
        if g["GroupName"].startswith(f"{NAME}-sg-"):
            try:
                ec2.delete_security_group(GroupId=g["GroupId"]); print("security group", g["GroupId"], "deleted")
            except Exception as e:
                print("security group", g["GroupId"], "delete later:", str(e)[:100])


def down():
    s = state()
    if s.get("distribution"):
        cfg = cf.get_distribution_config(Id=s["distribution"])
        c = cfg["DistributionConfig"]; c["Enabled"] = False
        cf.update_distribution(Id=s["distribution"], DistributionConfig=c, IfMatch=cfg["ETag"])
        print("distribution disabled; delete it once its status is Deployed")
    if s.get("instance"):
        ec2.terminate_instances(InstanceIds=[s["instance"]]); print("instance terminating")
        ec2.get_waiter("instance_terminated").wait(InstanceIds=[s["instance"]])
    if s.get("sg"):
        try:
            ec2.delete_security_group(GroupId=s["sg"])
        except Exception as e:
            print("sg delete later:", str(e)[:100])
    for n in ("users", "session_secret", "origin_secret"):
        try:
            ssm.delete_parameter(Name=f"/deeptrace/demo/{n}")
        except Exception:
            pass


if __name__ == "__main__":
    import argparse
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("up"); p.add_argument("--user", required=True); p.add_argument("--password-file", required=True)
    p = sub.add_parser("retire"); p.add_argument("--instance", required=True); p.add_argument("--distribution", required=True)
    p = sub.add_parser("update"); p.add_argument("--guest-code-file"); p.add_argument("--guest-until")
    p.add_argument("--public-url")
    for name in ("down", "status"):
        sub.add_parser(name)
    a = ap.parse_args()
    if a.cmd == "up":
        up(a.user, a.password_file)
    elif a.cmd == "retire":
        retire(a.instance, a.distribution)
    elif a.cmd == "update":
        update(a.guest_code_file, a.guest_until, a.public_url)
    else:
        {"down": down, "status": status}[a.cmd]()
