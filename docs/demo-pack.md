# Showcase demo pack

> **Retired.** This describes the pack used with the hosted sandbox demo, which no longer exists. The clips are
> not included in this repository (they come from public datasets; see `docs/data-notes.md`), and
> `scripts/demo_pack.py check` needs a running DeepTrace service with a login.

Seven short clips whose results are known in advance, and a check that runs them
through the live demo exactly as the upload page does. The clips are examples chosen to
show how the system behaves, including where it fails; they are not a measure of
accuracy. The error rates are in the report's known-error-rate tables.

## The clips

| File | Source | Condition | Expected | What it shows |
|---|---|---|---|---|
| 01-real-face.mp4 | SDFVD `real/v47.mp4` | unchanged | not flagged | A real face scored low by the trained video model (0.0034 in post-freeze run a32cecc3). |
| 02-fake-face.mp4 | SDFVD `fake/vs53.mp4` | unchanged | flagged | A face swap, flagged (0.998 in the same run). |
| 03-real-face-motion-blur.mp4 | SDFVD `real/v47.mp4` | motion blur | flagged (wrongly) | The same real face, blurred, is wrongly flagged (0.987). The report's field-conditions note says why. |
| 04-real-face-low-light.mp4 | SDFVD `real/v47.mp4` | low light with sensor noise | not flagged (0.403) | The score rises from 0.004 to 0.403, close to the line. The report's field-conditions note says low light makes the result unreliable. |
| 05-real-voice.wav | LibriSpeech, codec-check clip 02 | WAV | not flagged | Real read speech (12.5 s), scored low (0.020). |
| 06-synthetic-voice.wav | macOS text-to-speech, codec-check clip 16 | WAV | flagged | Synthetic speech, flagged (1.000). |
| 07-real-voice-room-echo.wav | LibriSpeech, codec-check clip 02 | room echo | not flagged (0.219) | The same real speech with room echo. Voice v1 wrongly flagged it (0.997); voice v2.1, retrained on degraded speech, does not. |

How they were chosen, before any of them was run through the service:

- **Faces:** from the frozen post-freeze SDFVD run records, the real clip and the fake clip whose
  scores are nearest the median of their class among correctly scored clips. Neither is a best case.
  `01` and `02` are the SDFVD files unchanged, so their SHA-256 matches the run record.
- **Voices:** from the codec check, the real clip of 10 s or more nearest the median of the
  correctly scored ones, and the longest text-to-speech clip.
- **Field conditions:** made with the evaluation's own degradations (`scripts/build_eval_manifests.py`),
  so `03`, `04` and `07` match the conditions in the post-freeze results.

`manifest.json` in the pack records each file's SHA-256, source, licence, condition and expected result.

## First check against the live demo (2026-11-27)

Six of the seven clips gave the expected result: 0.001, 0.999, 0.984 for the faces, and 0.020,
1.000, 0.997 for the voices. `04` did not: the service, which then scored 16 frames per video,
found a face in 3 dark frames and scored it 0.403 (not flagged), while the benchmark's 8 frames
had found none. The video models were validated on 8 frames, so the service was changed to
match (PR #21).

After #21 was deployed, `01` scored 0.004 (0.0034 in the benchmark) and `04` still scored 0.403
from faces found in its 8 frames. `04` is not byte-identical to the benchmark's low-light copy:
it was re-encoded on a newer ffmpeg build, and in that copy the face detector finds a face where
in the benchmark's it did not. Its expected result was therefore changed to what the validated
setting gives on this file, not to a different clip. All seven then gave the expected result.

## Voice model v2.1 (2026-11-29)

From 2026-11-29 the demo runs voice model v2.1 (`docs/v2-protocol.md`). `05` and `06` give the same
results as before (0.025 and 1.000); `07`, real speech with room echo, is no longer wrongly flagged
(0.219, against v1's 0.997). Its expected result changed with the model, not after looking at it on
the demo. The face clips are unchanged.

## Licences

- SDFVD: Mendeley Data, DOI 10.17632/bcmkfgct2s.1, CC BY 4.0. Real clips are Pexels stock footage.
- LibriSpeech: CC BY 4.0.
- Text-to-speech: made by the team with macOS `say`.

Credit SDFVD and LibriSpeech on the slide or screen where the clips are shown. In-the-Wild
(public figures, non-commercial) and FaceForensics++ (no redistribution) are deliberately not used.

## Building the pack

The SDFVD download runs on AWS, not a laptop:

```
python deploy/gpu_job.py launch demo_pack --instance-type c6i.large --max-hours 1
python deploy/gpu_job.py fetch <job> <dir>        # the video clips, in <dir>/pack
python scripts/demo_pack.py build --speech <codec-check speech dir> --out <dir>/pack
```

`build` keeps the clips already in the pack and rewrites `manifest.json` for all of them.
A copy of the finished pack is in the artifacts bucket under `demo/pack/`.

## Before the Showcase

The demo deletes reports after 24 hours, so run the check on the morning of the Showcase.
It also warms up the models, so the first live upload is not the slow one.

```
python scripts/demo_pack.py check --url https://<demo domain> --user <name> \
    --password-file ~/.deeptrace_demo_password <dir>/pack
```

It signs in, uploads each clip, waits for its report and prints the result next to the
expected one, with a link to each report. It exits 1 if any result differs. A difference
means something changed (the model, the server or the file), so find out what before showing it.
