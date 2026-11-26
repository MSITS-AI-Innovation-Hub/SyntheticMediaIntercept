# DeepTrace validation statement

Status: **draft**, to be frozen with `docs/benchmarks/validation_summary.json` on 2026-11-29.
This is the one place that says what the measured results support. The README, the reports
and the Showcase material should say no more than this.

## How the results were obtained
- Every test set was scored **once** with a configuration fixed beforehand on training and
  validation data (`docs/week5-evaluation-protocol.md`, `docs/audio-codec-protocol.md`).
  No threshold, calibration or model choice was made on test data.
- Test sets share no video, file name or identity with training or validation data
  (`docs/benchmarks/split_ids/disjointness_check.json`).
- Every result is reported, including the ones that miss the targets, with 95% confidence
  intervals (Wilson for rates, bootstrap for AUC). Run records are in `docs/benchmarks/runs/`.
- Targets from the proposal: accuracy of at least 85% and a false-positive rate below 10%.

## Video (frozen CLIP ViT-L/14 face model)
**What it supports.** On footage like its training sources (FaceForensics++, DFD, RTFS-10k
test sets) the model meets both targets as point estimates: accuracy 93-96%, false-positive
rate 2-9%. The upper ends of those false-positive intervals reach 10-16%, so even there
"below 10%" is not established.

**What it does not support.** On footage from sources it never saw it misses the targets.
Leaving one training source out at a time, accuracy falls to 65-84%. On the independent
Celeb-DF v2 test (518 videos, never used for any choice) it flagged **70% of real videos**
(false-positive rate 70.2%, 95% CI 63.1-76.5%) at an accuracy of 73%.

**How to read a video flag.** The model still ranks most fakes above most reals on
Celeb-DF (AUC 0.82), but its 0.5 cut-off does not carry over to unfamiliar footage. A video
flag on footage unlike the training data is a reason for an examiner to look closer, not
evidence on its own. Reports state this in their plain-language summary.

**What would change it.** A larger and more varied training set, and an operating point
fitted on validation data from the kind of footage DPS handles (body-cam, phone, CCTV).
No threshold will be tuned on Celeb-DF itself.

## Audio (frozen wav2vec2 XLS-R voice model)
To be completed from the MP3-augmented refit (`docs/audio-codec-protocol.md`). Until then:
on ASVspoof 2019 LA (71,237 clips, attack types unseen in training) accuracy 99.7% and
false-positive rate 0.16%; in a small out-of-domain check 5.5%; on MP3 audio the current
head flags most real speech, so MP3 files cannot set or flag the result.

## What DeepTrace does not claim
- That a file is authentic or fake. Reports give observations and scores, not verdicts,
  and are unsigned until a qualified examiner completes and signs them.
- That any score is a probability that the file is fake.
- Validation for forensic use. No DPS media, body-cam footage or modern voice-cloning
  system has been tested, and no examiner has reviewed the method.
