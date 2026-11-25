$env:Path += ';C:\Users\USER\tools\ffmpeg-zip\ffmpeg-9.1-essentials_build\bin'
$py='C:\Users\USER\tools\trainvenv\Scripts\python.exe'
foreach($t in @(@('docs\benchmarks\ffpp_c23_subset_manifest.csv','ffpp_c23_104_test'),@('data\raw\rtfs\test_manifest.csv','rtfs10k_test'),@('data\raw\dfd_split\test_manifest.csv','dfd_actor_split_test'),@('data\raw\sdfvd\test_manifest.csv','sdfvd_DEVELOPMENT'))){
  "=== $($t[1])"
  & $py scripts\run_clip_benchmark.py --manifest $t[0] --dataset-name $t[1] --out runs\clipml_$($t[1]).json 2>&1 | Where-Object { $_ -notmatch 'WARN|Loading weights' }
}
