#!/bin/bash
# CPU job (deploy/gpu_job.py launch demo_pack --instance-type c6i.large): the video half
# of the Showcase demo pack (docs/demo-pack.md). Fetches SDFVD on the instance and writes
# the chosen clips and their field-condition copies to /opt/job/out/pack, which the
# launcher uploads to S3. The speech half is built from the codec-check clips.
set -euxo pipefail
PY=""
for c in /opt/pytorch/bin/python /opt/conda/bin/python "$(command -v python3)"; do
  if [ -x "$c" ] && "$c" -c "import numpy, scipy" 2>/dev/null; then PY=$c; break; fi
done
test -n "$PY" || { echo "no python with numpy and scipy found"; exit 1; }
W=/opt/job/work
mkdir -p /opt/job/out "$W"
apt-get update -y && apt-get install -y ffmpeg unzip
bash deploy/jobs/fetch_sdfvd.sh "$W"
$PY scripts/demo_pack.py build --sdfvd data/raw/sdfvd --out /opt/job/out/pack
echo "{\"git_commit\": \"$(cat JOB_COMMIT)\", \"ffmpeg\": \"$(ffmpeg -version | head -1)\"}" > /opt/job/out/environment.json
