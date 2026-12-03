# Version 2 models: protocol

Written 2026-11-28, **before any v2 training or scoring**. Version 1 (frozen 2026-11-26, commit
1f2598c) stays on record unchanged; v2 is a new model with its own validation. The demo switches
to v2 only if v2 passes the deployment rule below on test data it never saw. Whatever the outcome,
the v2 results are published next to v1's.

## Why

Version 1 ranks fakes above real files well on unfamiliar data (AUC 0.96 on In-the-Wild, 0.997 on
ASVspoof 2021 DF, 0.82 on Celeb-DF v2) but wrongly flags many real files there at its fixed 0.5
cut-off (44.2%, 20.3% and 70.2%). The post-freeze results show why: it partly learned what its
training recordings sound and look like. Version 2 trains on more varied real data and on degraded
copies, and sets its cut-off on validation data closer to the field.

## Voice model v2

**Backbone:** facebook/wav2vec2-xls-r-300m at revision 1a640f32ac3e39899438a2931f9924c02f080a54,
frozen, as in v1. 4-second clips prepared and pooled by `scripts/audio_asvspoof.py` (`prep_clip`,
`pool_layers`), the code the pipeline calls.

**Data and splits**

| Set | Train | Validation | Test (scored once) |
|---|---|---|---|
| ASVspoof 2019 LA | train | dev | eval (71,237) |
| In-the-Wild | speakers with sha1(name) mod 10 ≥ 5 (19 speakers, 8,469 clips) | mod 10 = 4 (4 speakers, 1,866 clips) | mod 10 < 4 (32 speakers, 21,444 clips) |
| ASVspoof 2021 DF | — | — | the same 20,000-trial sample as the post-freeze run (seed 0) |

In-the-Wild is split by speaker, so no voice in the test set was heard in training or validation.
The split rule was fixed from speaker names alone, before any v2 score existed. ASVspoof 2021 DF,
the LA eval set and the In-the-Wild test speakers are used for nothing but the final test.

**Augmentation (training only).** Each training clip is used twice: clean, and once degraded, the
degradation picked by a hash of the file name from: MP3 (32-192 kbit/s), Opus (16-32 kbit/s), AAC
(64-128 kbit/s), telephone band (300-3,400 Hz at 8 kHz), white noise (5-20 dB SNR), and room
reverberation. Real and fake clips get the same degradations, so a codec or an echo is not a sign of
a fake. The reverberation uses random synthetic room responses with 0.2-0.9 s decay drawn per clip;
the post-freeze echo test used a fixed 0.3 s response generator, so v2's echo result is reported as
tested on a degradation type that was in training, with different parameters.

**Model and selection.** A logistic head on mean+std pooled hidden states, standardised. Candidates:
layer sets {6}, {3, 6, 9}, {6, 9, 12} and {3, 6, 9, 12}, each with weight decay 1e-2, 1e-3 and 1e-4
(12 in all). Chosen by the lowest mean of two equal error rates on validation: LA dev and In-the-Wild
validation, so the field-like data counts as much as the benchmark. Then the head's bias is shifted
so that 5% of In-the-Wild validation real clips score at or above 0.5. Nothing is chosen on test data.

**Testing.** The chosen head is put in `models/` on a branch and every test set is scored through
the pipeline's own audio module (`scripts/run_audio_benchmark.py`), as v1 was, once each:
In-the-Wild test speakers; the same clips under the four field conditions of the post-freeze run
(telephone, noise 10 dB, echo, Opus 16k) on a 2,000-clip sample of the test speakers (seed 1);
ASVspoof 2019 LA eval; the ASVspoof 2021 DF sample. Version 1's results on exactly the same
In-the-Wild test clips are taken from its existing run record (per-clip scores), not re-run.

**Deployment rule.** Voice v2 replaces v1 on the demo only if, at the fixed 0.5:
1. In-the-Wild test speakers: v2's false-positive rate is lower than v1's on the same clips, and its
   true-positive rate is no more than 5 points below v1's;
2. ASVspoof 2021 DF sample: v2's false-positive rate is lower than v1's 20.3%;
3. ASVspoof 2019 LA eval: v2's accuracy is at least 97% (v1: 99.5%).

If any condition fails, v1 stays and v2's results are published as a negative result.

## Face model v2

To be completed in this file **before** face v2 training starts. Planned: the same frozen CLIP
ViT-L/14 features and head form, trained on the v1 training crops plus degraded copies (H.264-like
compression at 360-480p, motion blur, low light with noise), and a face-finding step that retries
dark frames after brightening. Test sets: RTFS-10k test and SDFVD under the post-freeze conditions,
and Celeb-DF v2 official test if its 518 videos can be placed in the project's S3 bucket (it was run
on a team member's machine for v1, and needs its access form).

## Where things go

- Scripts: `scripts/audio_v2.py`; jobs: `deploy/jobs/voice_v2_train.sh`, `deploy/jobs/voice_v2_eval.sh`.
- Selection report, head and config from the training job; run records from the evaluation job, in
  `docs/benchmarks/runs/v2/`, each with its job and commit.
- Results and the deployment decision: appended to this file and to `docs/validation-statement.md`.

## Recorded after training, before any test result (2026-11-28, 11:30 UTC)

- **Split sizes.** The table above was estimated from the v1 run record, where 36 failed clips had
  no speaker field. In-the-Wild's own metadata, with the same rule, gives: train 8,473 clips
  (19 speakers), validation 1,866 (4), test 21,440 (31). The rule is unchanged.
- **Chosen head.** Training job `voice_v2_train-20261128T083414Z` (commit 4985f97): layers 3, 6 and 9,
  weight decay 0.01. All 12 candidates were within 0.0005 of each other on validation (mean EER
  0.0032-0.0037); the first in the list of the tied best was taken.
- **The cut-off rule's side effect.** Setting the bias so that 5% of In-the-Wild validation real
  clips score at or above 0.5 moved it a long way (shift −3.41): at 0.5 the head flags 5.0% of
  In-the-Wild validation real clips and 14.9% of ASVspoof 2019 LA dev real clips (v1: 0.27% on LA
  eval). The rule was applied as written; it is not changed before testing. Deployment rule 3 uses
  accuracy, which on LA eval (90% fake) can stay above 97% even with that false-positive rate, so the
  LA eval false-positive rate will be reported next to it.
- **v1 on the same test speakers** (from its run record, before any v2 test): false positives 37.0%
  (95% CI 36.2-37.8%, 14,782 real clips), true positives 99.0% (6,626 fake clips). Rule 1 therefore
  needs v2 below 37.0% false positives and at or above 94.0% true positives.

## Voice v2 results (2026-11-28) and the decision

Every test set was scored once through the pipeline's audio module (jobs
`voice_v2_eval-20261128T111705Z`, commit f3265fa, and `voice_v2_asv21-20261128T212940Z`, commit d566195;
head SHA-256 98fe4c98...). Fixed cut-off 0.5.

| Test set | v1 false positives | v2 false positives | v2 true positives |
|---|---|---|---|
| In-the-Wild test speakers (14,782 real, 6,626 fake) | 37.0% | **11.6%** (11.1-12.1%) | 99.5% (v1 99.0%) |
| ASVspoof 2021 DF sample (536 real, 19,464 fake) | 20.3% | **61.4%** (57.2-65.4%) | 100% |
| ASVspoof 2019 LA eval (7,354 real, 63,881 fake) | 0.27% | 11.5% | 99.99%; accuracy 98.8% (v1 99.5%) |

Under telephone, noise, echo and Opus (2,000 test-speaker clips) v2 wrongly flags 28%, 46%, 75% and
27% of real clips; v1's figures (33%, 38%, 99%, 69%) are from a different 2,000-clip sample.

**Decision: v2 does not replace v1.** Rules 1 and 3 pass; rule 2 fails (61.4% against v1's 20.3%).
The demo keeps v1.

**Why, found after the test (exploratory, not a basis for deployment).** v2 ranks fakes above real
recordings better than v1 on every set (AUC 0.998 on In-the-Wild test speakers and on ASVspoof 2021).
The failure is the cut-off rule: forcing exactly 5% false positives on the four validation speakers
moved the head's bias by +3.41, making it flag more, not less. Recomputed from the recorded scores
without that shift, v2 would have wrongly flagged 0.2% (In-the-Wild test speakers), 15.5% (ASVspoof
2021 DF) and 0.2% (LA eval). Because this was seen on test data, it cannot be used to choose a model.
A version with the head's own cut-off would need its rule written down first and testing on data no
model has been scored on.

## Voice v2.1: protocol (written 2026-11-29, before any v2.1 score)

**Model.** The v2 head exactly as trained (layers 3, 6 and 9, weight decay 0.01, same weights), with
the bias the training fitted: v2's shift of +3.41 is removed. Nothing else changes. The idea came from
v2's test results, so none of the sets v2 or v1 were scored on counts as evidence for v2.1.

**Fresh test sets, scored once each, for v2.1 and for v1 in the same job:**
1. ASVspoof 2021 DF: the next 20,000 trials of the same seed-0 shuffle of the eval subset, so no trial
   overlaps the 20,000 used before (`build_eval_manifests.py asv21df --seed 0 --skip 20000`).
2. ASVspoof 2021 LA (speech through telephone and VoIP codecs; Zenodo record 4837263, keys from
   asvspoof.org): 20,000 trials sampled uniformly from the eval subset with seed 0. Never used by any model.

**Deployment rule.** v2.1 replaces v1 on the demo only if, on **both** fresh sets at the fixed 0.5,
its false-positive rate is lower than v1's on the same trials and its true-positive rate is no more
than 2 points below v1's. Otherwise v1 stays. Results on sets used before are reported for
information only.

## Voice v2.1 results (2026-11-29) and the decision

Job `voice_v21_eval-20261129T040043Z` (commit 80fcb43) scored v2.1 and v1 once each on the two fresh
sets (an earlier launch stopped at the manifest step, reading the wrong keys file, before any trial
was scored). Fixed cut-off 0.5; 95% intervals.

The job scripts are `deploy/jobs/voice_v2_eval.sh`, `voice_v2_asv21.sh` and `voice_v21_eval.sh`.
Each expects `models/` as it was in its launch commit, so run it from that commit: f3265fa and
d566195 are on the branch `eval/voice-v2`, 80fcb43 on `eval/voice-v2.1`. Keep both branches.

| Fresh test set | v1 false positives | v2.1 false positives | v1 / v2.1 true positives | Rule |
|---|---|---|---|---|
| ASVspoof 2021 LA (1,915 real, 18,084 fake) | 25.8% (23.9-27.8) | **18.5%** (16.9-20.3) | 99.7% / 99.5% | pass |
| ASVspoof 2021 DF, fresh (586 real, 19,414 fake) | 22.0% (18.9-25.5) | **16.0%** (13.3-19.2) | 99.9% / 99.8% | pass |

AUC 0.991 → 0.992 (LA) and 0.996 → 0.998 (DF); EER 4.7% → 4.2% and 3.2% → 2.0%.

Where it is worse or still poor: real speech from ASVspoof's own corpus 1.6% → 5.3% false positives;
A-law and μ-law 2.7% → 4.1% and 4.1% → 7.0%; MP3-then-M4A 19% → 30%; GSM still 71% (v1 81%) and
low-bitrate MP3 46% (both). Better: PSTN 71% → 27%, VCC 2018 58% → 39%, VCC 2020 31% → 14%.

**Decision under the rule: v2.1 qualifies to replace v1** (lower false-positive rate on both fresh
sets, true positives within 0.2 points). Deployment waits for the team's approval and for the
report's known error rates to describe v2.1 instead of v1.
