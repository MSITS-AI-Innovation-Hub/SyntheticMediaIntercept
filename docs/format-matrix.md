# Format matrix (measured on this machine)

All rows run the full path: ingest, working copy, analysis, scoring, report. Rows labelled A are ffmpeg test patterns with no face and prove the container path only. Rows labelled B reuse SDFVD development clips and are not a test set. Rows labelled C are one real and one synthetic speech clip (LibriSpeech and macOS text-to-speech when run for the docs), not a test set.

| Input | Format | Result | Modules | Score | Band | Seconds | Note |
|---|---|---|---|---|---|---|---|
| A synthetic-test (no face) | mp4 | PASS | ['video_baseline', 'audio_w2v2'] | 0.0 | not_flagged | 113.2 |  |
| A synthetic-test (no face) | mov | PASS | ['video_baseline', 'audio_w2v2'] | 0.0 | not_flagged | 0.5 |  |
| A synthetic-test (no face) | avi | PASS | ['video_baseline', 'audio_w2v2'] | 0.0 | not_flagged | 0.4 |  |
| A synthetic-test (tone) | mp3 | PASS | ['video', 'audio_w2v2'] | 0.0 | not_flagged | 0.2 |  |
| A synthetic-test (tone) | wav | PASS | ['video', 'audio_w2v2'] | 0.0 | not_flagged | 0.2 |  |
| A synthetic-test (tone) | m4a | PASS | ['video', 'audio_w2v2'] | 0.0 | not_flagged | 0.2 |  |
| B transcoded SDFVD real | mp4 | PASS | ['video_clip', 'audio_baseline'] | 0.0001 | not_flagged | 3.2 |  |
| B transcoded SDFVD real | mov | PASS | ['video_clip', 'audio_baseline'] | 0.0001 | not_flagged | 1.5 |  |
| B transcoded SDFVD real | avi | PASS | ['video_clip', 'audio_baseline'] | 0.0 | not_flagged | 0.8 |  |
| B transcoded SDFVD real | mp3 | SKIP | [] | None |  | 0 | source has no audio |
| B transcoded SDFVD real | wav | SKIP | [] | None |  | 0 | source has no audio |
| B transcoded SDFVD real | m4a | SKIP | [] | None |  | 0 | source has no audio |
| B transcoded SDFVD fake | mp4 | PASS | ['video_clip', 'audio_baseline'] | 0.9866 | flagged_at_fixed_0.5 | 1.7 |  |
| B transcoded SDFVD fake | mov | PASS | ['video_clip', 'audio_baseline'] | 0.9866 | flagged_at_fixed_0.5 | 1.7 |  |
| B transcoded SDFVD fake | avi | PASS | ['video_clip', 'audio_baseline'] | 0.3457 | inconclusive | 0.8 |  |
| B transcoded SDFVD fake | mp3 | SKIP | [] | None |  | 0 | source has no audio |
| B transcoded SDFVD fake | wav | SKIP | [] | None |  | 0 | source has no audio |
| B transcoded SDFVD fake | m4a | SKIP | [] | None |  | 0 | source has no audio |
| C real speech under test pattern | mp4 | PASS | ['video_baseline', 'audio_w2v2'] | 0.1315 | not_flagged | 0.4 |  |
| C real speech under test pattern | mov | PASS | ['video_baseline', 'audio_w2v2'] | 0.1315 | not_flagged | 0.4 |  |
| C real speech under test pattern | avi | PASS | ['video_baseline', 'audio_w2v2'] | 0.1555 | not_flagged | 0.4 |  |
| C real speech | mp3 | PASS | ['video', 'audio_w2v2'] | 0.0774 | not_flagged | 0.2 |  |
| C real speech | wav | PASS | ['video', 'audio_w2v2'] | 0.051 | not_flagged | 0.2 |  |
| C real speech | m4a | PASS | ['video', 'audio_w2v2'] | 0.1315 | not_flagged | 0.2 |  |
| C synthetic speech under test pattern | mp4 | PASS | ['video_baseline', 'audio_w2v2'] | 1.0 | flagged_at_fixed_0.5 | 0.5 |  |
| C synthetic speech under test pattern | mov | PASS | ['video_baseline', 'audio_w2v2'] | 1.0 | flagged_at_fixed_0.5 | 0.5 |  |
| C synthetic speech under test pattern | avi | PASS | ['video_baseline', 'audio_w2v2'] | 1.0 | flagged_at_fixed_0.5 | 0.4 |  |
| C synthetic speech | mp3 | PASS | ['video', 'audio_w2v2'] | 1.0 | flagged_at_fixed_0.5 | 0.2 |  |
| C synthetic speech | wav | PASS | ['video', 'audio_w2v2'] | 1.0 | flagged_at_fixed_0.5 | 0.2 |  |
| C synthetic speech | m4a | PASS | ['video', 'audio_w2v2'] | 1.0 | flagged_at_fixed_0.5 | 0.2 |  |

Passed 24 of 30 rows.