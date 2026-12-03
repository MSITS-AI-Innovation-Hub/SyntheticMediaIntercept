#!/bin/bash
# GPU job (deploy/gpu_job.py): voice model v2.1, the test run (docs/v2-protocol.md, 'Voice v2.1').
# Launched from a commit whose models/ hold the v2.1 head and models/v1/ the v1 head. Both are scored,
# once each, through the pipeline's own audio module on two sets no model was scored on before:
# ASVspoof 2021 LA (20,000 trials, seed 0) and the next 20,000 ASVspoof 2021 DF trials (--skip 20000).
set -euxo pipefail
PY=""
for c in /opt/pytorch/bin/python /opt/conda/bin/python "$(command -v python3)"; do
  if [ -x "$c" ] && "$c" -c "import torch; assert torch.cuda.is_available()" 2>/dev/null; then PY=$c; break; fi
done
test -n "$PY" || { echo "no python with CUDA torch found"; exit 1; }
OUT=/opt/job/out
W=/opt/job/work
RUNS=$OUT/runs
mkdir -p "$OUT" "$W" "$RUNS"
apt-get update -y && apt-get install -y ffmpeg unzip
$PY -m pip install -q transformers scipy opencv-python-headless pydantic huggingface_hub
nvidia-smi --query-gpu=name,driver_version --format=csv > "$OUT/gpu.txt"
echo "{\"git_commit\": \"$(cat JOB_COMMIT)\", \"python\": \"$($PY -V)\", \"ffmpeg\": \"$(ffmpeg -version | head -1)\"}" > "$OUT/environment.json"
grep -q '"w2v2-head-v2.1"' models/audio_w2v2_head.cfg.json || { echo "models/ does not hold the v2.1 head"; exit 1; }
grep -q '"w2v2-asvspoof-head-2"' models/v1/audio_w2v2_head.cfg.json || { echo "models/v1/ does not hold the v1 head"; exit 1; }
mkdir -p models/v21 && cp models/audio_w2v2_head.npz models/audio_w2v2_head.cfg.json models/v21/
sha256sum models/v21/audio_w2v2_head.npz models/v1/audio_w2v2_head.npz > "$OUT/head_sha256.txt"
save() { aws s3 cp --recursive "$OUT" "$JOB_S3/out/" --only-show-errors || true; }
use() { cp "models/$1/audio_w2v2_head.npz" "models/$1/audio_w2v2_head.cfg.json" models/; }
both() {  # both MANIFEST NAME GROUPS: score with v2.1, then with v1
  use v21; $PY scripts/run_audio_benchmark.py --manifest "$1" --dataset-name "v21__$2" --out "$RUNS" --group-by "$3"
  use v1;  $PY scripts/run_audio_benchmark.py --manifest "$1" --dataset-name "v1__$2" --out "$RUNS" --group-by "$3"
  save
}

# 1. ASVspoof 2021 LA eval, 20,000 trials (seed 0). Checksum from the Zenodo record.
curl -sL --retry 5 -o "$W/LA-keys-full.tar.gz" https://www.asvspoof.org/asvspoof2021/LA-keys-full.tar.gz
mkdir -p "$W/lakeys" && tar -xzf "$W/LA-keys-full.tar.gz" -C "$W/lakeys"
# The archive also holds the speaker-verification keys (keys/LA/ASV); the countermeasure keys are keys/LA/CM.
$PY scripts/build_eval_manifests.py asv21la --keys "$W/lakeys/keys/LA/CM/trial_metadata.txt" --n 20000 --seed 0 --out "$W/la21"
curl -sL --retry 5 https://zenodo.org/api/records/4837263 -o "$W/la21_record.json"
read URL MD5 < <($PY -c "import json,sys; f=[x for x in json.load(open(sys.argv[1]))['files'] if x['key']=='ASVspoof2021_LA_eval.tar.gz'][0]; print(f['links']['self'], f['checksum'].split(':')[1])" "$W/la21_record.json")
curl -sL --retry 5 -o "$W/la21.tar.gz" "$URL"
echo "$MD5  $W/la21.tar.gz" | md5sum -c -
tar -xzf "$W/la21.tar.gz" -C "$W/la21" -T "$W/la21/members.txt" 2> "$W/tar_la.err" || true
rm "$W/la21.tar.gz"
n=$(find "$W/la21/ASVspoof2021_LA_eval/flac" -name '*.flac' | wc -l)
echo "LA extracted $n of 20000"; test "$n" = 20000
cp "$W/la21/manifest.csv" "$OUT/asv21la_sample_manifest.csv"
both "$W/la21/manifest.csv" "ASVspoof2021-LA-eval-sample20000" "codec,transmission,attack"
rm -rf "$W/la21"

# 2. ASVspoof 2021 DF, the next 20,000 trials of the seed-0 shuffle (disjoint from the post-freeze sample).
curl -sL --retry 5 -o "$W/DF-keys-full.tar.gz" https://www.asvspoof.org/asvspoof2021/DF-keys-full.tar.gz
tar -xzf "$W/DF-keys-full.tar.gz" -C "$W"
$PY scripts/build_eval_manifests.py asv21df --keys "$W/keys/DF/CM/trial_metadata.txt" --n 20000 --seed 0 --skip 20000 --out "$W/df21"
cp "$W/df21/manifest.csv" "$OUT/asv21df_fresh_sample_manifest.csv"
declare -A MD5S=([00]=4f2cbae07cf3ede2a1dde3b8d2ee55ea [01]=1578c89ab433c2b60b1dce93bdf8fbec
                 [02]=5497a35f0126e94a1d7a7d26db57b4f7 [03]=42b7512ba2943e98a32a53c9608cf83c)
for p in 00 01 02 03; do
  f="$W/part$p.tar.gz"
  curl -sL --retry 5 -o "$f" "https://zenodo.org/records/4835108/files/ASVspoof2021_DF_eval_part$p.tar.gz?download=1"
  echo "${MD5S[$p]}  $f" | md5sum -c -
  tar -xzf "$f" -C "$W/df21" -T "$W/df21/members.txt" 2> "$W/tar_$p.err" || true
  rm "$f"
done
n=$(find "$W/df21/ASVspoof2021_DF_eval/flac" -name '*.flac' | wc -l)
echo "DF extracted $n of 20000"; test "$n" = 20000
both "$W/df21/manifest.csv" "ASVspoof2021-DF-eval-fresh-sample20000" "codec,source,vocoder"
