#!/bin/bash
# Fetch SDFVD (Mendeley Data, DOI 10.17632/bcmkfgct2s.1, CC BY 4.0) into
# data/raw/sdfvd/{real,fake}/ with the manifest the scripts expect.
# Usage (repo root): bash deploy/jobs/fetch_sdfvd.sh WORKDIR
# curl, not Python urllib: Mendeley answers urllib's default client with 403.
set -euxo pipefail
WORK=$1
curl -sL --retry 5 -o "$WORK/sdfvd_files.json" \
  "https://data.mendeley.com/public-api/datasets/bcmkfgct2s/files?folder_id=root&version=1"
URL=$(python3 -c "import json, sys; print(json.load(open(sys.argv[1]))[0]['content_details']['download_url'])" "$WORK/sdfvd_files.json")
curl -sL --retry 5 -o "$WORK/SDFVD.zip" "$URL"
test "$(stat -c %s "$WORK/SDFVD.zip")" = 182044263
unzip -q -o "$WORK/SDFVD.zip" -d "$WORK"
mkdir -p data/raw/sdfvd/real data/raw/sdfvd/fake
cp "$WORK"/SDFVD/videos_real/*.mp4 data/raw/sdfvd/real/
cp "$WORK"/SDFVD/videos_fake/*.mp4 data/raw/sdfvd/fake/
cp docs/benchmarks/sdfvd_manifest.csv data/raw/sdfvd/test_manifest.csv
