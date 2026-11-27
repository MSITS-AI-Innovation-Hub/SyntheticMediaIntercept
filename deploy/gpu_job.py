"""Run a one-off GPU job on AWS and collect its outputs.

The committed repo (git HEAD) is packaged to S3, a g5.xlarge starts from the AWS
Deep Learning AMI, runs deploy/jobs/<name>.sh from the repo root, uploads
/opt/job/out and its log to s3://<bucket>/jobs/<job id>/, and terminates itself.

Cost guard: the instance terminates when the job ends or fails, and in any case
after --max-hours. Nothing is left running.

  python deploy/gpu_job.py launch audio_codec --inputs DIR [--max-hours 6]
  python deploy/gpu_job.py status <job id>
  python deploy/gpu_job.py fetch <job id> DEST

Needs AWS profile `deeptrace` (aws sso login --profile deeptrace). The bucket is
deeptrace-<account>-artifacts unless DEEPTRACE_ARTIFACTS_BUCKET is set.
"""
import argparse, json, os, subprocess, sys, time
from pathlib import Path

import boto3

ROOT = Path(__file__).resolve().parents[1]
S = boto3.Session(profile_name=os.environ.get("AWS_PROFILE", "deeptrace"), region_name="us-east-1")
ec2, iam, s3, ssm = (S.client(x) for x in ("ec2", "iam", "s3", "ssm"))
NAME = "deeptrace-gpu-job"
AMI_PARAM = "/aws/service/deeplearning/ami/x86_64/oss-nvidia-driver-gpu-pytorch-2.14-ubuntu-26.04/latest/ami-id"


def bucket() -> str:
    acct = S.client("sts").get_caller_identity()["Account"]
    return os.environ.get("DEEPTRACE_ARTIFACTS_BUCKET") or f"deeptrace-{acct}-artifacts"


USERDATA = r"""#!/bin/bash
exec > /var/log/job.log 2>&1
set -x
shutdown -h +__MAX_MIN__
P=s3://__BUCKET__/__PREFIX__
finish() {
  aws s3 cp --recursive /opt/job/out "$P/out/" || true
  echo "$1" | aws s3 cp - "$P/status.txt"
  aws s3 cp /var/log/job.log "$P/log.txt"
  shutdown -h now
  exit 0
}
mkdir -p /opt/job/repo /opt/job/out && cd /opt/job
aws s3 cp "$P/code.tar.gz" . && tar -xzf code.tar.gz -C repo || finish failed_setup
aws s3 cp --recursive "$P/inputs/" repo/inputs/ || true
echo running | aws s3 cp - "$P/status.txt"
cd repo && JOB_S3="$P" bash deploy/jobs/__NAME__.sh && finish done || finish failed
"""


def _role(bkt: str) -> None:
    trust = {"Version": "2012-10-17", "Statement": [{"Effect": "Allow", "Principal": {"Service": "ec2.amazonaws.com"},
                                                     "Action": "sts:AssumeRole"}]}
    try:
        iam.create_role(RoleName=NAME, AssumeRolePolicyDocument=json.dumps(trust),
                        Description="DeepTrace one-off GPU jobs: read/write s3 jobs/ only")
    except iam.exceptions.EntityAlreadyExistsException:
        pass
    iam.attach_role_policy(RoleName=NAME, PolicyArn="arn:aws:iam::aws:policy/AmazonSSMManagedInstanceCore")
    pol = {"Version": "2012-10-17", "Statement": [
        {"Effect": "Allow", "Action": ["s3:GetObject", "s3:PutObject"], "Resource": f"arn:aws:s3:::{bkt}/jobs/*"},
        {"Effect": "Allow", "Action": "s3:ListBucket", "Resource": f"arn:aws:s3:::{bkt}",
         "Condition": {"StringLike": {"s3:prefix": "jobs/*"}}}]}
    iam.put_role_policy(RoleName=NAME, PolicyName="jobs-prefix", PolicyDocument=json.dumps(pol))
    try:
        iam.create_instance_profile(InstanceProfileName=NAME)
        iam.add_role_to_instance_profile(InstanceProfileName=NAME, RoleName=NAME)
        time.sleep(12)  # new instance profiles take a moment to become usable
    except iam.exceptions.EntityAlreadyExistsException:
        pass


def _network() -> tuple[list[str], str]:
    """Public subnets in every zone of one VPC (GPU capacity varies by zone) and an
    egress-only security group."""
    subnets = ec2.describe_subnets(Filters=[{"Name": "default-for-az", "Values": ["true"]}])["Subnets"]
    if not subnets:
        subnets = [x for x in ec2.describe_subnets()["Subnets"] if x["MapPublicIpOnLaunch"]]
    vpc = subnets[0]["VpcId"]
    subnets = sorted((x for x in subnets if x["VpcId"] == vpc), key=lambda x: x["AvailabilityZone"])
    groups = ec2.describe_security_groups(Filters=[{"Name": "group-name", "Values": [NAME]},
                                                   {"Name": "vpc-id", "Values": [vpc]}])["SecurityGroups"]
    sg = groups[0]["GroupId"] if groups else ec2.create_security_group(
        GroupName=NAME, Description="DeepTrace GPU jobs: no inbound", VpcId=vpc)["GroupId"]
    return [x["SubnetId"] for x in subnets], sg


def launch(a) -> None:
    if subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True).stdout.strip():
        sys.exit("commit first: the job runs git HEAD so its results trace to a recorded commit")
    if not (ROOT / "deploy" / "jobs" / f"{a.name}.sh").exists():
        sys.exit(f"no deploy/jobs/{a.name}.sh")
    commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    job = f"{a.name}-{time.strftime('%Y%m%dT%H%M%SZ', time.gmtime())}"
    bkt, prefix = bucket(), f"jobs/{job}/"
    code = subprocess.run(["git", "archive", "--format=tar.gz", "HEAD"], cwd=ROOT, capture_output=True, check=True).stdout
    # Inside the archive, JOB_COMMIT records which commit ran.
    s3.put_object(Bucket=bkt, Key=prefix + "code.tar.gz", Body=_with_commit(code, commit), ServerSideEncryption="AES256")
    if a.inputs:
        for p in sorted(Path(a.inputs).rglob("*")):
            if p.is_file():
                s3.upload_file(str(p), bkt, prefix + "inputs/" + p.relative_to(a.inputs).as_posix(),
                               ExtraArgs={"ServerSideEncryption": "AES256"})
    _role(bkt)
    subnets, sg = _network()
    ami = ssm.get_parameter(Name=AMI_PARAM)["Parameter"]["Value"]
    ud = (USERDATA.replace("__MAX_MIN__", str(int(a.max_hours * 60))).replace("__BUCKET__", bkt)
          .replace("__PREFIX__", prefix.rstrip("/")).replace("__NAME__", a.name))
    for subnet in subnets:
        try:
            r = _run(ami, ud, subnet, sg, job, a)
            break
        except ec2.exceptions.ClientError as e:
            if e.response["Error"]["Code"] != "InsufficientInstanceCapacity" or subnet == subnets[-1]:
                raise
            print(f"no {a.instance_type} capacity in {subnet}; trying the next zone")
    iid = r["Instances"][0]["InstanceId"]
    print(json.dumps({"job": job, "instance": iid, "commit": commit, "s3": f"s3://{bkt}/{prefix}",
                      "terminates_after_hours": a.max_hours}, indent=1))


def _run(ami, ud, subnet, sg, job, a):
    return ec2.run_instances(
        ImageId=ami, InstanceType=a.instance_type, MinCount=1, MaxCount=1, UserData=ud,
        IamInstanceProfile={"Name": NAME}, InstanceInitiatedShutdownBehavior="terminate",
        BlockDeviceMappings=[{"DeviceName": "/dev/sda1", "Ebs": {"VolumeSize": 150, "VolumeType": "gp3",
                                                                 "Encrypted": True, "DeleteOnTermination": True}}],
        MetadataOptions={"HttpTokens": "required", "HttpEndpoint": "enabled"},
        NetworkInterfaces=[{"DeviceIndex": 0, "SubnetId": subnet, "Groups": [sg], "AssociatePublicIpAddress": True}],
        TagSpecifications=[{"ResourceType": "instance", "Tags": [{"Key": "Name", "Value": f"{NAME}-{a.name}"},
                                                                 {"Key": "deeptrace-job", "Value": job}]}])


def _with_commit(targz: bytes, commit: str) -> bytes:
    import io, tarfile
    src, out = tarfile.open(fileobj=io.BytesIO(targz), mode="r:gz"), io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:gz") as dst:
        for m in src.getmembers():
            dst.addfile(m, src.extractfile(m) if m.isfile() else None)
        info = tarfile.TarInfo("JOB_COMMIT"); data = commit.encode(); info.size = len(data)
        dst.addfile(info, io.BytesIO(data))
    return out.getvalue()


def status(a) -> None:
    bkt = bucket()
    try:
        st = s3.get_object(Bucket=bkt, Key=f"jobs/{a.job}/status.txt")["Body"].read().decode().strip()
    except s3.exceptions.NoSuchKey:
        st = "starting"
    inst = ec2.describe_instances(Filters=[{"Name": "tag:deeptrace-job", "Values": [a.job]}])["Reservations"]
    states = [i["State"]["Name"] for r in inst for i in r["Instances"]]
    print(json.dumps({"job": a.job, "status": st, "instance_states": states}))


def fetch(a) -> None:
    bkt, prefix, dest = bucket(), f"jobs/{a.job}/", Path(a.dest)
    for page in s3.get_paginator("list_objects_v2").paginate(Bucket=bkt, Prefix=prefix):
        for o in page.get("Contents", []):
            rel = o["Key"][len(prefix):]
            if rel.startswith(("out/", "log.txt", "status.txt")):
                (dest / rel).parent.mkdir(parents=True, exist_ok=True)
                s3.download_file(bkt, o["Key"], str(dest / rel))
                print(rel)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("launch"); p.add_argument("name"); p.add_argument("--inputs")
    p.add_argument("--max-hours", type=float, default=6); p.add_argument("--instance-type", default="g5.xlarge")
    p = sub.add_parser("status"); p.add_argument("job")
    p = sub.add_parser("fetch"); p.add_argument("job"); p.add_argument("dest")
    a = ap.parse_args()
    {"launch": launch, "status": status, "fetch": fetch}[a.cmd](a)
