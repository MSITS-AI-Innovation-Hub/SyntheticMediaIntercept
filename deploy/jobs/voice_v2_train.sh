#!/bin/bash
# GPU job (deploy/gpu_job.py): voice model v2, training and selection (docs/v2-protocol.md).
# Downloads ASVspoof 2019 LA and In-the-Wild (or takes them from the bucket's job cache),
# splits In-the-Wild by speaker, extracts features of the training and validation clips only,
# and fits and chooses the head. Test clips are not read. Outputs go to /opt/job/out.
set -euxo pipefail
PY=""
for c in /opt/pytorch/bin/python /opt/conda/bin/python "$(command -v python3)"; do
  if [ -x "$c" ] && "$c" -c "import torch; assert torch.cuda.is_available()" 2>/dev/null; then PY=$c; break; fi
done
test -n "$PY" || { echo "no python with CUDA torch found"; exit 1; }
OUT=/opt/job/out
W=/opt/job/work
mkdir -p "$OUT" "$W"
apt-get update -y && apt-get install -y ffmpeg unzip
$PY -m pip install -q transformers scipy huggingface_hub
nvidia-smi --query-gpu=name,driver_version --format=csv > "$OUT/gpu.txt"
echo "{\"git_commit\": \"$(cat JOB_COMMIT)\", \"python\": \"$($PY -V)\", \"ffmpeg\": \"$(ffmpeg -version | head -1)\"}" > "$OUT/environment.json"
# Datasets are kept once in the bucket (under jobs/, the only prefix job instances may use).
CACHE="$(dirname "$JOB_S3")/_cache"
fetch() {  # fetch NAME URL-or-command: from the cache, else from the source, then into the cache
  if aws s3 cp "$CACHE/$1" "$W/$1" --only-show-errors; then return 0; fi
  eval "$2"
  aws s3 cp "$W/$1" "$CACHE/$1" --only-show-errors || true
}

# ASVspoof 2019 LA (Edinburgh DataShare), checked against the published MD5.
fetch LA.zip 'curl -sL --retry 5 -o "$W/LA.zip" "https://datashare.ed.ac.uk/server/api/core/bitstreams/a9f87c35-f055-4015-80e2-2fdff0d46269/content"'
echo "30c98f11d8b2bc21f2c257bfd78bb5c5  $W/LA.zip" | md5sum -c -
unzip -q "$W/LA.zip" -d "$W" && rm "$W/LA.zip"

# In-the-Wild (Hugging Face mueller91/In-The-Wild).
fetch release_in_the_wild.zip "$PY -c \"from huggingface_hub import hf_hub_download; hf_hub_download('mueller91/In-The-Wild', 'release_in_the_wild.zip', repo_type='dataset', local_dir='$W')\""
unzip -q "$W/release_in_the_wild.zip" -d "$W/itw" && rm "$W/release_in_the_wild.zip"
ITW=$(dirname "$(find "$W/itw" -name meta.csv | head -1)")
$PY scripts/build_eval_manifests.py itw --root "$ITW"

$PY scripts/audio_v2.py split --manifest "$ITW/manifest.csv" --out "$OUT/itw_split"
$PY scripts/audio_v2.py extract --la "$W/LA" --itw "$ITW" --split "$OUT/itw_split" --out "$W/feats"
$PY scripts/audio_v2.py fit --feats "$W/feats" --out "$OUT"
