# Format matrix (measured on this machine)

All rows run the full path: ingest, working copy, analysis, scoring, report. Rows labelled A are ffmpeg test patterns with no face and prove the container path only. Rows labelled B reuse SDFVD development clips and are not a test set. Rows labelled C are one real and one synthetic speech clip (LibriSpeech and macOS text-to-speech when run for the docs), not a test set.

| Input | Format | Result | Modules | Score | Band | Seconds | Note |
|---|---|---|---|---|---|---|---|
| A synthetic-test (no face) | mp4 | PASS | ['video_baseline', 'audio_w2v2'] | 0.0 | not_flagged | 5.6 |  |
| A synthetic-test (no face) | mov | PASS | ['video_baseline', 'audio_w2v2'] | 0.0 | not_flagged | 0.3 |  |
| A synthetic-test (no face) | avi | PASS | ['video_baseline', 'audio_w2v2'] | 0.3201 | not_flagged | 0.3 |  |
| A synthetic-test (tone) | mp3 | PASS | ['video', 'audio_w2v2'] | 0.0 | not_flagged | 0.2 |  |
| A synthetic-test (tone) | wav | PASS | ['video', 'audio_w2v2'] | 0.0 | not_flagged | 0.4 |  |
| A synthetic-test (tone) | m4a | PASS | ['video', 'audio_w2v2'] | 0.0 | not_flagged | 0.3 |  |
| B transcoded SDFVD real | all | SKIP | [] | None |  | 0 | data/raw/sdfvd not on this machine |
| B transcoded SDFVD fake | all | SKIP | [] | None |  | 0 | data/raw/sdfvd not on this machine |
| C real speech under test pattern | mp4 | PASS | ['video_baseline', 'audio_w2v2'] | 0.0711 | not_flagged | 0.3 |  |
| C real speech under test pattern | mov | PASS | ['video_baseline', 'audio_w2v2'] | 0.0711 | not_flagged | 0.3 |  |
| C real speech under test pattern | avi | PASS | ['video_baseline', 'audio_w2v2'] | 0.7969 | inconclusive | 0.3 |  |
| C real speech | mp3 | PASS | ['video', 'audio_w2v2'] | 0.9148 | inconclusive | 0.2 |  |
| C real speech | wav | PASS | ['video', 'audio_w2v2'] | 0.0322 | not_flagged | 0.2 |  |
| C real speech | m4a | PASS | ['video', 'audio_w2v2'] | 0.0711 | not_flagged | 0.2 |  |
| C synthetic speech under test pattern | mp4 | PASS | ['video_baseline', 'audio_w2v2'] | 1.0 | flagged_at_fixed_0.5 | 0.3 |  |
| C synthetic speech under test pattern | mov | PASS | ['video_baseline', 'audio_w2v2'] | 1.0 | flagged_at_fixed_0.5 | 0.3 |  |
| C synthetic speech under test pattern | avi | PASS | ['video_baseline', 'audio_w2v2'] | 0.8201 | inconclusive | 0.3 |  |
| C synthetic speech | mp3 | PASS | ['video', 'audio_w2v2'] | 1.0 | inconclusive | 0.2 |  |
| C synthetic speech | wav | PASS | ['video', 'audio_w2v2'] | 1.0 | flagged_at_fixed_0.5 | 0.2 |  |
| C synthetic speech | m4a | PASS | ['video', 'audio_w2v2'] | 1.0 | flagged_at_fixed_0.5 | 0.2 |  |

Passed 18 of 20 rows.