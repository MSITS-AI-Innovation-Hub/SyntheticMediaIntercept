#!/bin/bash
# GPU job (deploy/gpu_job.py): post-freeze evaluation (docs/post-freeze-evaluation-protocol.md).
# Video robustness on RTFS-10k test and SDFVD, then In-the-Wild, field-condition audio and an
# ASVspoof 2021 DF sample. Run records go to /opt/job/out/runs and are uploaded to $JOB_S3
# (set by deploy/gpu_job.py) after each stage, so a late failure keeps earlier results.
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
save() { aws s3 cp --recursive "$OUT" "$JOB_S3/out/" --only-show-errors || true; }

# V1: RTFS-10k test split (the frozen test set), six conditions.
$PY scripts/rtfs_fetch.py --raw "$W/rtfs_raw" --out "$W/rtfs" --n-train 0 --n-val 0 --n-test 100
$PY scripts/build_eval_manifests.py degrade --manifest "$W/rtfs/labels.csv" --kind video --out "$W/rtfs_deg"
for c in original 480p_crf30 360p_crf38 low_light_noise motion_blur 15fps; do
  $PY scripts/run_clip_benchmark.py --manifest "$W/rtfs_deg/$c/manifest.csv" --dataset-name "RTFS-10k-test__$c" --out "$RUNS"
done
save

# V2: SDFVD (development data), six conditions.
bash deploy/jobs/fetch_sdfvd.sh "$W"
$PY scripts/build_eval_manifests.py degrade --manifest data/raw/sdfvd/test_manifest.csv --kind video --out "$W/sdfvd_deg"
for c in original 480p_crf30 360p_crf38 low_light_noise motion_blur 15fps; do
  $PY scripts/run_clip_benchmark.py --manifest "$W/sdfvd_deg/$c/manifest.csv" --dataset-name "SDFVD__$c" --out "$RUNS"
done
save

# A1: In-the-Wild, every clip.
$PY -c "from huggingface_hub import hf_hub_download; hf_hub_download('mueller91/In-The-Wild', 'release_in_the_wild.zip', repo_type='dataset', local_dir='$W')"
unzip -q "$W/release_in_the_wild.zip" -d "$W/itw" && rm "$W/release_in_the_wild.zip"
ITW=$(dirname "$(find "$W/itw" -name meta.csv | head -1)")
$PY scripts/build_eval_manifests.py itw --root "$ITW"
cp "$ITW/manifest.csv" "$OUT/itw_manifest.csv"
$PY scripts/run_audio_benchmark.py --manifest "$ITW/manifest.csv" --dataset-name InTheWild --out "$RUNS"
save

# A3: field-condition audio on a 2,000-clip In-the-Wild sample (seed 1).
$PY scripts/build_eval_manifests.py sample --manifest "$ITW/manifest.csv" --n 2000 --seed 1 --out "$ITW/sample2000.csv"
cp "$ITW/sample2000.csv" "$OUT/itw_sample2000.csv"
$PY scripts/run_audio_benchmark.py --manifest "$ITW/sample2000.csv" --dataset-name "InTheWild-sample2000__original" --out "$RUNS"
$PY scripts/build_eval_manifests.py degrade --manifest "$ITW/sample2000.csv" --kind audio --out "$W/itw_deg"
for c in telephone_8k noise_10db echo opus_16k; do
  $PY scripts/run_audio_benchmark.py --manifest "$W/itw_deg/$c/manifest.csv" --dataset-name "InTheWild-sample2000__$c" --out "$RUNS"
done
save
rm -rf "$W/itw" "$W/itw_deg"

# A2: ASVspoof 2021 DF, 20,000 eval trials sampled with seed 0 before scoring.
curl -sL --retry 5 -o "$W/DF-keys-full.tar.gz" https://www.asvspoof.org/asvspoof2021/DF-keys-full.tar.gz
tar -xzf "$W/DF-keys-full.tar.gz" -C "$W"
$PY scripts/build_eval_manifests.py asv21df --keys "$W/keys/DF/CM/trial_metadata.txt" --n 20000 --seed 0 --out "$W/asv21"
cp "$W/asv21/manifest.csv" "$OUT/asv21df_sample_manifest.csv"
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
$PY scripts/run_audio_benchmark.py --manifest "$W/asv21/manifest.csv" --dataset-name "ASVspoof2021-DF-eval-sample20000" \
  --out "$RUNS" --group-by codec,source,vocoder
save
