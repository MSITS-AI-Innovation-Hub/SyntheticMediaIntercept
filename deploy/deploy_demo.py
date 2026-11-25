"""Deploy (or destroy) the DeepTrace demo on AWS. DEMONSTRATION ONLY: no DPS or real case media.

Architecture (see docs/aws-deployment-design.md):
  viewer --HTTPS--> CloudFront (default cert) --HTTP :8000--> EC2 (c6i.xlarge, IMDSv2, encrypted EBS, no SSH)
  * EC2 security group allows :8000 only from the CloudFront origin-facing prefix list.
  * The app also requires an X-Origin-Verify header that only the distribution adds.
  * The app requires a login; credentials live in SSM Parameter Store (SecureString).
  * Management is through SSM Session Manager (no inbound ports, no key pair).
  * Uploads are deleted after analysis, reports after 24 h. CloudTrail is the account's Control Tower trail.

Usage: python deploy/deploy_demo.py up   |   python deploy/deploy_demo.py down   |   python deploy/deploy_demo.py status
Needs AWS profile `deeptrace` and the network file %TEMP%/net.txt ("vpc subnet sg"), subnet2.txt for a 2nd AZ.
"""
import io, json, secrets, sys, tarfile, tempfile, time
from pathlib import Path
import boto3

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
S = boto3.Session(profile_name="deeptrace", region_name="us-east-1")
ec2, iam, ssm, s3, cf = (S.client(x) for x in ("ec2", "iam", "ssm", "s3", "cloudfront"))
BUCKET = "deeptrace-123456789012-artifacts"
NAME = "deeptrace-demo"
TMP = Path(tempfile.gettempdir())
STATE = TMP / "deeptrace_demo_state.json"


def state():
    return json.loads(STATE.read_text()) if STATE.exists() else {}


def save(**kw):
    s = state(); s.update(kw); STATE.write_text(json.dumps(s, indent=1))


def build_tar():
    keep = ["backend", "models/clip_ml_head.npz", "models/clip_ml_head.cfg.json",
            "models/face_detection_yunet_2023mar.onnx", "scripts/deeptrace_face.py", "scripts/dt_common.py",
            "docs/benchmarks/validation_summary.json"]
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
/opt/deeptrace/venv/bin/pip install -q transformers numpy scipy opencv-python-headless fastapi "uvicorn[standard]" python-multipart pydantic boto3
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
HF_HOME=/opt/deeptrace/hf /opt/deeptrace/venv/bin/python -c "from transformers import CLIPModel; CLIPModel.from_pretrained('openai/clip-vit-large-patch14')"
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


def up():
    from backend.web import hash_password
    net = (TMP / "net.txt").read_text().split()
    vpc = net[0]
    subnets = [net[1]] + ([(TMP / "subnet2.txt").read_text().strip()] if (TMP / "subnet2.txt").exists() else [])
    pw = secrets.token_urlsafe(16)
    origin = secrets.token_urlsafe(32)
    for n, v in (("users", json.dumps({"demo": hash_password(pw)})), ("session_secret", secrets.token_urlsafe(32)),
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
    print("LOGIN user: demo   password:", pw)
    print("Bootstrap takes about 10 minutes; check with: python deploy/deploy_demo.py status")


def status():
    s = state()
    print(json.dumps(s, indent=1))
    if s.get("instance"):
        print("instance state:", ec2.describe_instances(InstanceIds=[s["instance"]])["Reservations"][0]["Instances"][0]["State"]["Name"])
    if s.get("distribution"):
        print("distribution status:", cf.get_distribution(Id=s["distribution"])["Distribution"]["Status"])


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
    {"up": up, "down": down, "status": status}[sys.argv[1]]()
