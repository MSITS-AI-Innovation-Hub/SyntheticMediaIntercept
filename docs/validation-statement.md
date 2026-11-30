# DeepTrace validation statement

Status: **frozen 2026-11-26** with `docs/benchmarks/validation_summary.json` (commit 1f2598c; planned
for 2026-11-29). Later results are added as new dated entries, never by changing these.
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
**What it supports.** On ASVspoof 2019 LA (71,237 clips; attack types never seen in
training) the model meets both targets, clean (accuracy 99.5%, false-positive rate 0.27%)
and as MP3 (99.7%, 0.33%).

**What it does not support.** Outside ASVspoof the evidence is a small codec check (30 real
LibriSpeech clips, 12 macOS text-to-speech clips): every synthetic clip was flagged, and
1/30 real clips as WAV, 3/30 as AAC and 4/30 as MP3 were too. Those intervals reach 17-30%,
so a false-positive rate below 10% is not established on other recordings. Body-cam, phone
and noisy audio and modern voice-cloning systems are untested.

**MP3.** The first audio model flagged about 70% of real MP3 speech. It was refit with an
MP3 copy of every training clip under a protocol written before the run
(`docs/audio-codec-protocol.md`); the evaluation set was scored once. The replaced model's
results stay in `models/audio_w2v2_head.cfg.json`.

## Added after the freeze (2026-11-26): field conditions
Run under `docs/post-freeze-evaluation-protocol.md`, written before the runs; the frozen figures
above are unchanged. Figures: `docs/benchmarks/post_freeze_results.json`; run records:
`docs/benchmarks/runs/post_freeze/`.

**Video under body-cam-like conditions** (RTFS-10k test and SDFVD, each condition scored once):
at original quality the frozen results reproduce (SDFVD exactly). Lower frame rate (15 fps)
makes no difference. Compression and blur raise false positives sharply: 17% at 480p, 43-53% at
360p with heavy compression, 26-41% with motion blur, while fakes are still mostly caught. In
low light with sensor noise the face step often finds no face (76 of 200 and 60 of 106 videos),
and of the videos it can score the model flags no fakes at all.

**What this means for DPS footage:** body-cam, phone and CCTV evidence is often compressed,
blurred or dark. Until the video model is trained and validated on such footage, a video flag on
degraded footage is a reason for an examiner to look closer, never evidence on its own, and a
"not flagged" result on dark footage carries almost no information. Reports say this in their
plain-language summary.

## Added after the freeze (2026-11-26): real-world audio
**In-the-Wild** (real and deepfake speech of public figures from the internet, every clip scored
once): the voice model catches 99.4% of the deepfakes but flags **44.2% of the real recordings**
(95% CI 43.6-44.9%), accuracy 72.0%. It still ranks fakes above reals well (AUC 0.96): its 0.5
cut-off, fitted on studio-quality ASVspoof audio, does not carry over to real-world recordings.

Recording conditions drive the false positives: old, low-fidelity recordings have nearly all real
clips flagged, clean modern ones 6-12%. On the same 2,000 clips, room echo raises the false-positive
rate from 45% to 99%, Opus at 16 kbit/s to 69% and added noise to 38%; a telephone band lowers it
to 33%. **An audio flag is therefore weak evidence on its own, and on echoey, old or heavily
compressed recordings it carries almost no information.** Reports say this in their plain-language
summary.

**ASVspoof 2021 DF** (20,000 evaluation trials sampled with seed 0 before scoring, scored once;
speech passed through MP3, M4A and OGG codecs): the voice model catches 99.9% of the deepfakes but
flags **20.3% of the 536 real recordings** (95% CI 17.2-24.0%). Accuracy (99.4%) is not the figure to
quote here: 97% of the trials are fake. Where the real speech came from drives the false positives,
not the codec: speech from the corpus behind the training data is flagged 1.9% of the time
(311 clips), Voice Conversion Challenge 2020 speech 27.1% (118) and VCC 2018 speech 66.4% (107).
Together with In-the-Wild this shows the voice model has partly learned what its training recordings
sound like, so real speech recorded differently is taken for synthetic.

## Voice model v2.1, in use from 2026-11-29
The voice model was retrained after the freeze, under a protocol written before any training or
testing (`docs/v2-protocol.md`): ASVspoof 2019 LA plus In-the-Wild training speakers, with a degraded
copy of every clip (MP3, Opus, AAC, telephone, noise or reverberation). The first version, v2, failed
one of its own deployment rules (61.4% false positives on ASVspoof 2021 DF, from a cut-off rule that
backfired) and was not used. v2.1 is the same head with the cut-off the training fitted; its rule was
written down first and it was tested once, with v1 on the same trials, on two sets no model had been
scored on:

| Test set | v1 false positives | v2.1 false positives | v2.1 true positives |
|---|---|---|---|
| ASVspoof 2021 LA, phone and VoIP codecs (1,915 real) | 25.8% | **18.5%** (16.9-20.3%) | 99.5% |
| ASVspoof 2021 DF, fresh sample (586 real) | 22.0% | **16.0%** (13.3-19.2%) | 99.8% |

It passed its rule on both and replaced v1. **It still does not meet the 10% false-positive target**,
and real GSM mobile-phone audio is wrongly flagged 71% of the time; reports say so in their
plain-language summary. v1's frozen figures and post-freeze results above stay on record as v1's.

## What DeepTrace does not claim
- That a file is authentic or fake. Reports give observations and scores, not verdicts,
  and are unsigned until a qualified examiner completes and signs them.
- That any score is a probability that the file is fake.
- Validation for forensic use. No DPS media, body-cam footage or modern voice-cloning
  system has been tested, and no examiner has reviewed the method.
