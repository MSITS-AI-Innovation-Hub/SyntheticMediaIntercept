#!/bin/bash
# GPU job (deploy/gpu_job.py): MP3-augmented refit of the audio head
# (docs/audio-codec-protocol.md), the codec check with the new head, and the
# format matrix with SDFVD. Runs from the repo root on a Deep Learning AMI.
# Outputs go to /opt/job/out, which the launcher uploads to S3.
set -euxo pipefail
# The AMI's PyTorch environment: the first python that imports torch with CUDA.
PY=""
for c in /opt/pytorch/bin/python /opt/conda/bin/python "$(command -v python3)"; do
  if [ -x "$c" ] && "$c" -c "import torch; assert torch.cuda.is_available()" 2>/dev/null; then PY=$c; break; fi
done
test -n "$PY" || { echo "no python with CUDA torch found"; exit 1; }
OUT=/opt/job/out
WORK=/opt/job/work
mkdir -p "$OUT" "$WORK"
git_commit=$(cat JOB_COMMIT)

apt-get update -y && apt-get install -y ffmpeg unzip
$PY -m pip install -q transformers scipy opencv-python-headless fastapi python-multipart pydantic

# 1. ASVspoof 2019 LA from Edinburgh DataShare, checked against the published MD5.
curl -sL --retry 5 -o "$WORK/LA.zip" \
  "https://datashare.ed.ac.uk/server/api/core/bitstreams/a9f87c35-f055-4015-80e2-2fdff0d46269/content"
echo "30c98f11d8b2bc21f2c257bfd78bb5c5  $WORK/LA.zip" | md5sum -c -
unzip -q "$WORK/LA.zip" -d "$WORK" && rm "$WORK/LA.zip"

# 2-3. Features for clean + MP3 copies, fit on train, choose on dev, score eval once.
(cd scripts && $PY audio_codec_retrain.py extract --la "$WORK/LA" --out "$WORK/feats_codec.npz")
(cd scripts && $PY audio_codec_retrain.py fit --feats "$WORK/feats_codec.npz" \
   --out "$OUT/audio_codec_model.json" --head "$OUT/audio_w2v2_head.npz")

# 4. Codec check through the pipeline's audio module, old head then new head.
$PY scripts/audio_codec_check.py --real inputs/speech/real --fake inputs/speech/tts --out "$OUT/codec_check_old_head.json"
cp "$OUT/audio_w2v2_head.npz" models/audio_w2v2_head.npz
$PY scripts/audio_codec_check.py --real inputs/speech/real --fake inputs/speech/tts --out "$OUT/codec_check_new_head.json"

# 5. Format matrix with SDFVD (Mendeley Data, CC BY 4.0) and the new head.
URL=$($PY -c "import json, urllib.request; print(json.load(urllib.request.urlopen('https://data.mendeley.com/public-api/datasets/bcmkfgct2s/files?folder_id=root&version=1'))[0]['content_details']['download_url'])")
curl -sL --retry 5 -o "$WORK/SDFVD.zip" "$URL"
test "$(stat -c %s "$WORK/SDFVD.zip")" = 182044263
unzip -q "$WORK/SDFVD.zip" -d "$WORK"
mkdir -p data/raw/sdfvd/real data/raw/sdfvd/fake
cp "$WORK"/SDFVD/videos_real/*.mp4 data/raw/sdfvd/real/
cp "$WORK"/SDFVD/videos_fake/*.mp4 data/raw/sdfvd/fake/
$PY scripts/format_matrix.py --speech-real inputs/speech/real/29.flac --speech-fake inputs/speech/tts/0.aiff
cp docs/format-matrix.md "$OUT/format-matrix.md"

nvidia-smi --query-gpu=name,driver_version --format=csv > "$OUT/gpu.txt"
echo "{\"git_commit\": \"$git_commit\", \"python\": \"$($PY -V)\", \"ffmpeg\": \"$(ffmpeg -version | head -1)\"}" > "$OUT/environment.json"
