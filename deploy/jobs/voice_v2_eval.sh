#!/bin/bash
# GPU job (deploy/gpu_job.py): voice model v2, the test run (docs/v2-protocol.md). Launched from a
# commit whose models/audio_w2v2_head.* are the v2 head chosen by voice_v2_train, so every set is
# scored through the pipeline's own audio module, as v1 was. Each set is scored once.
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
grep -q '"w2v2-head-v2"' models/audio_w2v2_head.cfg.json || { echo "models/ does not hold the v2 head"; exit 1; }
sha256sum models/audio_w2v2_head.npz > "$OUT/head_sha256.txt"
save() { aws s3 cp --recursive "$OUT" "$JOB_S3/out/" --only-show-errors || true; }
CACHE="$(dirname "$JOB_S3")/_cache"
fetch() {
  if aws s3 cp "$CACHE/$1" "$W/$1" --only-show-errors; then return 0; fi
  eval "$2"
  aws s3 cp "$W/$1" "$CACHE/$1" --only-show-errors || true
}

# In-the-Wild test speakers, and the field conditions on a 2,000-clip sample of them.
fetch release_in_the_wild.zip "$PY -c \"from huggingface_hub import hf_hub_download; hf_hub_download('mueller91/In-The-Wild', 'release_in_the_wild.zip', repo_type='dataset', local_dir='$W')\""
unzip -q "$W/release_in_the_wild.zip" -d "$W/itw" && rm "$W/release_in_the_wild.zip"
ITW=$(dirname "$(find "$W/itw" -name meta.csv | head -1)")
$PY scripts/build_eval_manifests.py itw --root "$ITW"
$PY scripts/audio_v2.py split --manifest "$ITW/manifest.csv" --out "$OUT/itw_split"
cp "$OUT/itw_split/itw_test.csv" "$OUT/itw_split/itw_test_sample2000.csv" "$ITW/"
$PY scripts/run_audio_benchmark.py --manifest "$ITW/itw_test.csv" --dataset-name "v2__InTheWild-test-speakers" --out "$RUNS"
save
$PY scripts/run_audio_benchmark.py --manifest "$ITW/itw_test_sample2000.csv" --dataset-name "v2__InTheWild-test-sample2000__original" --out "$RUNS"
$PY scripts/build_eval_manifests.py degrade --manifest "$ITW/itw_test_sample2000.csv" --kind audio --out "$W/itw_deg"
for c in telephone_8k noise_10db echo opus_16k; do
  $PY scripts/run_audio_benchmark.py --manifest "$W/itw_deg/$c/manifest.csv" --dataset-name "v2__InTheWild-test-sample2000__$c" --out "$RUNS"
done
save
rm -rf "$W/itw" "$W/itw_deg"

# ASVspoof 2019 LA eval.
fetch LA.zip 'curl -sL --retry 5 -o "$W/LA.zip" "https://datashare.ed.ac.uk/server/api/core/bitstreams/a9f87c35-f055-4015-80e2-2fdff0d46269/content"'
echo "30c98f11d8b2bc21f2c257bfd78bb5c5  $W/LA.zip" | md5sum -c -
unzip -q "$W/LA.zip" -d "$W" && rm "$W/LA.zip"
$PY scripts/audio_v2.py la-eval --la "$W/LA"
$PY scripts/run_audio_benchmark.py --manifest "$W/LA/eval_manifest.csv" --dataset-name "v2__ASVspoof2019-LA-eval" --out "$RUNS" --group-by attack
save
rm -rf "$W/LA"

# ASVspoof 2021 DF: the same 20,000-trial sample as the post-freeze run (seed 0).
curl -sL --retry 5 -o "$W/DF-keys-full.tar.gz" https://www.asvspoof.org/asvspoof2021/DF-keys-full.tar.gz
tar -xzf "$W/DF-keys-full.tar.gz" -C "$W"
$PY scripts/build_eval_manifests.py asv21df --keys "$W/keys/DF/CM/trial_metadata.txt" --n 20000 --seed 0 --out "$W/asv21"
declare -A MD5=([00]=4f2cbae07cf3ede2a1dde3b8d2ee55ea [01]=1578c89ab433c2b60b1dce93bdf8fbec
                [02]=5497a35f0126e94a1d7a7d26db57b4f7 [03]=42b7512ba2943e98a32a53c9608cf83c)
for p in 00 01 02 03; do
  f="$W/part$p.tar.gz"
  curl -sL --retry 5 -o "$f" "https://zenodo.org/records/4835108/files/ASVspoof2021_DF_eval_part$p.tar.gz?download=1"
  echo "${MD5[$p]}  $f" | md5sum -c -
  tar -xzf "$f" -C "$W/asv21" -T "$W/asv21/members.txt" 2> "$W/tar_$p.err" || true
  rm "$f"
done
n=$(find "$W/asv21/ASVspoof2021_DF_eval/flac" -name '*.flac' | wc -l)
echo "extracted $n of 20000"; test "$n" = 20000
$PY scripts/run_audio_benchmark.py --manifest "$W/asv21/manifest.csv" --dataset-name "v2__ASVspoof2021-DF-eval-sample20000" \
  --out "$RUNS" --group-by codec,source,vocoder
save
