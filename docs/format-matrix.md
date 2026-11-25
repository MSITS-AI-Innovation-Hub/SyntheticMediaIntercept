# Format matrix (measured on this machine)

All rows run the full path: ingest, working copy, analysis, scoring, report. Rows labelled A are ffmpeg test patterns with no face and prove the container path only. Rows labelled B reuse SDFVD development clips and are not a test set.

| Input | Format | Result | Modules | Score | Band | Seconds | Note |
|---|---|---|---|---|---|---|---|
| A synthetic-test (no face) | mp4 | PASS | ['video_baseline', 'audio_baseline'] | 0.4376 | not_flagged | 8.5 |  |
| A synthetic-test (no face) | mov | PASS | ['video_baseline', 'audio_baseline'] | 0.4376 | not_flagged | 0.3 |  |
| A synthetic-test (no face) | avi | PASS | ['video_baseline', 'audio_baseline'] | 0.4415 | not_flagged | 0.3 |  |
| A synthetic-test (tone) | mp3 | PASS | ['video', 'audio_baseline'] | 0.2513 | not_flagged | 0.1 |  |
| A synthetic-test (tone) | wav | PASS | ['video', 'audio_baseline'] | 0.2512 | not_flagged | 0.1 |  |
| A synthetic-test (tone) | m4a | PASS | ['video', 'audio_baseline'] | 0.2504 | not_flagged | 0.1 |  |
| B transcoded SDFVD real | mp4 | PASS | ['video_trained', 'audio_baseline'] | 0.0014 | not_flagged | 1.3 |  |
| B transcoded SDFVD real | mov | PASS | ['video_trained', 'audio_baseline'] | 0.0014 | not_flagged | 0.9 |  |
| B transcoded SDFVD real | avi | PASS | ['video_trained', 'audio_baseline'] | 0.0902 | not_flagged | 0.5 |  |
| B transcoded SDFVD real | mp3 | SKIP | [] | None |  | 0 | source has no audio |
| B transcoded SDFVD real | wav | SKIP | [] | None |  | 0 | source has no audio |
| B transcoded SDFVD real | m4a | SKIP | [] | None |  | 0 | source has no audio |
| B transcoded SDFVD fake | mp4 | PASS | ['video_trained', 'audio_baseline'] | 0.9008 | flagged_at_fixed_0.5 | 0.7 |  |
| B transcoded SDFVD fake | mov | PASS | ['video_trained', 'audio_baseline'] | 0.9008 | flagged_at_fixed_0.5 | 0.7 |  |
| B transcoded SDFVD fake | avi | PASS | ['video_trained', 'audio_baseline'] | 0.9642 | flagged_at_fixed_0.5 | 0.5 |  |
| B transcoded SDFVD fake | mp3 | SKIP | [] | None |  | 0 | source has no audio |
| B transcoded SDFVD fake | wav | SKIP | [] | None |  | 0 | source has no audio |
| B transcoded SDFVD fake | m4a | SKIP | [] | None |  | 0 | source has no audio |

Passed 12 of 18 rows.