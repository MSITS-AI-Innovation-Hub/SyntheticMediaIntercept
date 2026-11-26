#!/bin/bash
# GPU job (deploy/gpu_job.py): the format matrix with SDFVD and the speech
# clips in inputs/speech, using the committed models. Writes docs/format-matrix.md
# to /opt/job/out for review.
set -euxo pipefail
PY=""
for c in /opt/pytorch/bin/python /opt/conda/bin/python "$(command -v python3)"; do
  if [ -x "$c" ] && "$c" -c "import torch; assert torch.cuda.is_available()" 2>/dev/null; then PY=$c; break; fi
done
test -n "$PY" || { echo "no python with CUDA torch found"; exit 1; }
OUT=/opt/job/out
WORK=/opt/job/work
mkdir -p "$OUT" "$WORK"
apt-get update -y && apt-get install -y ffmpeg unzip
$PY -m pip install -q transformers scipy opencv-python-headless fastapi python-multipart pydantic
bash deploy/jobs/fetch_sdfvd.sh "$WORK"
$PY scripts/format_matrix.py --speech-real inputs/speech/real/29.flac --speech-fake inputs/speech/tts/0.aiff
cp docs/format-matrix.md "$OUT/format-matrix.md"
echo "{\"git_commit\": \"$(cat JOB_COMMIT)\", \"python\": \"$($PY -V)\", \"ffmpeg\": \"$(ffmpeg -version | head -1)\"}" > "$OUT/environment.json"
