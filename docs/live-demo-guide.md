# The demo, explained

> **Retired.** This guide was written for the hosted sandbox demo shown at the Mississippi AI Innovation Hub
> Showcase on 2026-12-04. That AWS account has been closed and the demo no longer exists. The screens and
> the explanations below still describe the same web interface, which you can run locally
> (see `docs/setup.md`). Mentions of the live address, the demo password and the guest link are historical.

A guide to everything you can see in the DeepTrace demo, and how it works underneath, so you can
walk anyone through it and answer the technical questions.

## In one breath

DeepTrace checks a video or audio file for signs that a face or a voice was made or changed by AI.
It gives a score, tells you how often that score is wrong on files like this one, and keeps a
tamper-evident record of everything it did to the file. It never says "real" or "fake": it is built
for investigators, and a court needs to know how far a result can be trusted.

## Two ways to run it

| | Live demo | On this laptop |
|---|---|---|
| Address | https://EXAMPLE_DISTRIBUTION_ID.cloudfront.net | http://127.0.0.1:8010 |
| Runs on | An AWS server (details below) | Your Mac |
| Sign in | `sameen`, password in `~/.deeptrace_demo_password` | The same |
| New uploads | Yes, about 8 seconds for a short clip | No: the models only run on the server |
| Use it for | The real demo | Practice, and a backup if the venue network fails |

**Starting the laptop copy.** It serves the seven demo reports, copied from the live demo with
their videos, frames and audit logs:

```
cd ~/Desktop/deeptrace
.venv/bin/python scripts/local_demo.py fetch --url https://EXAMPLE_DISTRIBUTION_ID.cloudfront.net   # refresh the copies
.venv/bin/python scripts/local_demo.py serve --port 8010                                    # then open http://127.0.0.1:8010
```

Run `fetch` after the morning demo check, so the copies match what the live demo shows.

**The QR code on the last slide** signs a phone in as `guest`, with no password, until
5 Dec 06:00 UTC. Guests see the same demo clips and can analyse 6 files an hour each. A signed-in
session lasts one hour, so sign in again before the demo if the laptop has been idle.

## What is on screen

### Sign-in
Username and password. Five wrong attempts from one address locks that address out for 15 minutes.

### Dashboard (Home)
- **Banner:** this is a demonstration system, not for real case media; reports and file copies are
  deleted after 24 hours.
- **Counters:** analyses so far, and how many were flagged, inconclusive or not flagged.
- **Demo clips:** the seven clips with known answers, each card showing its result and score.
  Tap one to open its report.
- **New analysis:** drop a file (MP4, MOV, AVI, MP3, WAV or M4A, up to 100 MB), add a case number,
  and press **Analyse evidence**. Optional case details (requestor, chain-of-custody fields, the
  officer's statement) go into the report.
- **Live progress:** after upload you watch the real steps as they are recorded: uploaded,
  fingerprinted, working copy verified, face model, voice model, report written, playable copy made.
  The fingerprint and each model's score appear as soon as they exist.
- **Recent cases.**

### The report
The report is the product. From top to bottom:

1. **Result and score.** A gauge from 0 to 1 and one of four results:
   - **Flagged**: a trained model scored 0.5 or more.
   - **Inconclusive**: the face model scored between 0.297 and 0.5. 0.297 is the point where the
     model wrongly flagged 10% of real videos in validation. The voice model has no inconclusive
     band.
   - **Not flagged**: below that. This does not mean the file is authentic.
   - **No score**: no model could score the file, for example a video with no face in it.
2. **Model scores.** Each model's score, and which one set the result. If a file has both a face and
   a voice, the higher score sets the result, because a file is suspect if either part is.
3. **File examined.** Name, SHA-256 fingerprint (with a Copy button), size, what it contains, and
   "Working copy verified: hashes match".
4. **Play the file.** The video or audio itself, with a score track under it on the same clock:
   one mark per frame or window the model scored, green below 0.3, amber 0.3 to 0.5, red 0.5 or
   above. While it plays, a playhead moves across the track, the timeline and the waveform, the
   scored frame lights up, and the readout shows the score for that moment. The face model scores
   8 single frames, so between them the readout shows the latest one ("frame at 1.0 s · 1.000").
   Tap the track to jump. Browsers cannot play every format (the demo face clips use an old MPEG-4
   codec), so the server makes a playable H.264 copy. The page says when it is a converted copy;
   the analysis always uses the original.
5. **What this means.** One plain sentence on how far to trust this result, worked out from the
   model's measured error rates. For example: "On video like its training data, the face model wrongly
   flags 2-9% of real videos. That rises to as much as 53% on heavily compressed or blurred video, and
   70% on a dataset it never saw, so a flag on footage like that is weak evidence." Under it: the score
   is not a probability, not flagged does not mean authentic, and the report is unsigned.
6. **What the face model saw.** The 8 frames it scored, outlined by score. Click one to enlarge it,
   step through with the arrow keys, or press **Play from here**.
7. **What the voice model heard.** The waveform with suspicious windows shaded, and a spectrogram
   (time left to right, pitch bottom to top). Point at it to read the score at that moment.
8. **Details for analysts**, folded so the page stays short; click a heading to open it:
   - *Scores and flagged moments*: each model's score and every moment that crossed 0.5.
   - *Known error rates* (open): one short table for the model that scored this file. It shows real
     files wrongly flagged, fakes caught and accuracy, green where it meets the targets and red
     where it doesn't. *Every test set, with 95% confidence intervals* opens the full tables.
   - *Chain of custody*: both fingerprints and whether they match, with links to the audit log and
     the JSON.
   - *Statement and file metadata*: only when an officer's statement was entered.
   - *Examination record*: the SWGDE 18-Q-002 section 5 fields.
   - *Limitations*.
9. **Where in the file.** A timeline of every scored segment. It is on the printed copy; on screen
   the player's score track shows the same thing.
10. **Print / Save PDF** gives a paper version with a cover page and a QR code back to the report.
    Every folded section opens for printing, so the paper copy is complete.

### Audit log
Every step done to the file, with timestamps and fingerprints: received, working copy made and
compared, each model's result with the model's own fingerprint, images made, report written, and
playable copy made. The log is append-only: nothing is ever edited or removed. Analysing the same
file again adds to it, so you can see each analysis of that file.

### Compare
Two reports side by side. The demo uses clip 01 (a real face, 0.004) next to clip 03 (the same face
with motion blur, 0.989) to show how much image quality moves the score.

### Cases
Every report on the server, searchable by case number, file name or fingerprint.

### About
What DeepTrace is, how it works in five steps, what each result means, a chart of how often it is
wrong (on the data it was built for, and on harder files), what it does not claim, and the data used.
It is the only page that is open without signing in.

### Also
Light and dark themes (the sun/moon button). On a phone the side menu becomes a bottom tab bar.

## The seven demo clips

| Clip | What it is | Score | Why it is in the demo |
|---|---|---|---|
| 01 | A real face (SDFVD dataset) | 0.004, not flagged | The normal case |
| 02 | A face swap (SDFVD) | 0.998, flagged | Catching a deepfake |
| 03 | Clip 01 with motion blur | 0.989, **wrongly** flagged | Where it fails, shown on purpose |
| 04 | Clip 01 in low light with sensor noise | 0.403, not flagged | Close to the line; the report warns low light is unreliable |
| 05 | Real read speech (LibriSpeech) | 0.025, not flagged | A real voice |
| 06 | Text-to-speech (macOS) | 1.000, flagged | A synthetic voice |
| 07 | Clip 05 with room echo | 0.219, not flagged | The old voice model wrongly flagged this (0.997); the retrained one does not |

They were picked by a rule fixed before any of them was run: the clip nearest the middle of its
group's scores, not the most impressive one. The morning check (`docs/demo-pack.md`) uploads all
seven and compares each result with this table.

## What happens when a file is uploaded

1. **Upload.** The file is streamed to disk under a fixed name, never the name it was sent with, so
   a crafted file name cannot reach anything. The size limit is checked as it arrives.
2. **Fingerprint.** SHA-256 of the file. The fingerprint is also the report's ID (its first 12
   characters), so the same file always gets the same report address.
3. **Working copy.** The file is copied and the copy is fingerprinted. If the two fingerprints
   differ, the analysis stops. Every later step uses the copy, so the original is never touched.
   This follows SWGDE 18-V-001.
4. **Face model.** Takes 8 frames spread evenly through the video, finds the face in each with
   YuNet (a small face detector), and scores each face crop. The file's face score is based on the
   average over the frames. If no face is found, the report says so and the face model gives no
   score.
5. **Voice model.** Cuts the audio into 4-second windows (up to 16, spread across the file), skips
   near-silent ones, scores each, and averages.
6. **Scoring.** Turns the model scores into one of the four results (see "The report" above).
7. **Pictures.** Frame thumbnails, waveform and spectrogram, made from the working copy and each
   fingerprinted.
8. **Report.** Written as JSON (the record), Markdown and HTML. The report file is fingerprinted too.
9. **Playable copy.** For the player on the report page; it is fingerprinted in the audit log.
10. **Demo clean-up.** On the demo, the working copy is deleted straight away, and the report and
    playable copy after 24 hours.

The server runs one analysis at a time, because the models are large and share memory. A second
upload waits its turn, and the progress page says so.

## The models

Both models follow the same idea: take a large network that someone else trained on huge amounts of
data, keep it **frozen** (unchanged), and train only a small classifier on top of the features it
produces. Training is cheap, the large network is the exact published version (pinned to a specific
revision), and the part we trained is a file of about 13 kB (face) or 74 kB (voice) whose
fingerprint is recorded.

### Face model
- **Backbone:** OpenAI CLIP ViT-L/14, a vision transformer trained on 400 million image-text pairs.
  Frozen.
- **What we use from it:** the internal summary vector (the CLS token) from three of its layers
  (12, 16 and 20 of 24). Middle layers keep fine texture detail that the last layer throws away,
  and that detail is where face-swap artefacts show.
- **Classifier:** logistic regression on those features, trained on face crops from three public
  deepfake datasets: FaceForensics++ (compressed, c23), Google/Jigsaw DFD and RTFS-10k.
- **Calibration:** Platt scaling, fitted on validation videos only, maps the classifier's output to
  a 0-1 score.
- **Face detector:** YuNet (OpenCV), a small ONNX model.

### Voice model (version 2.1)
- **Backbone:** Meta's wav2vec2 XLS-R 300M, a speech model trained on 436,000 hours of speech in
  128 languages. Frozen.
- **What we use from it:** layers 3, 6 and 9, averaged over time (mean and standard deviation),
  from 4-second clips at 16 kHz.
- **Classifier:** logistic regression trained on ASVspoof 2019 LA (the standard voice-spoofing
  benchmark) plus In-the-Wild (real and fake speech of public figures). Every training clip was also
  added once in degraded form: MP3, Opus, AAC, telephone band, noise or room echo.
- **History:** v1 was trained on studio-quality speech only, and flagged 44% of real recordings from
  the real world. v2.1 was retrained on degraded audio under a plan written before training and
  replaced v1 on 29 Nov. A v2 in between failed its own pre-written test and was never used.

### Where the work ran
The training and evaluation jobs ran on AWS GPU machines (g5.xlarge, one NVIDIA A10G), started by
`deploy/gpu_job.py`. Each machine shuts itself down when its job ends. Every job is tagged in git
(`jobs/<job id>`), so each result can be traced to the exact code that produced it. The demo server
itself has no GPU: it runs the models on CPU.

## How accurate it is, and how to say it

| Test | Accuracy | Real files wrongly flagged |
|---|---|---|
| Faces, the kind of video it was trained on | 93-96% | 2-9% |
| Faces, a dataset it never saw (Celeb-DF v2) | 73% | 70% |
| Faces, the same test videos clean vs. heavily compressed | 95% vs. 67% | 7% vs. 53% |
| Voices, phone and internet-call audio (ASVspoof 2021 LA) | catches 99.5% of fakes | 18.5% |
| Voices, a fresh sample of voice deepfakes (ASVspoof 2021 DF) | catches 99.8% of fakes | 16.0% |
| Voices, real GSM mobile-phone audio | | 71% |

The targets were at least 85% accuracy, and under 10% of real files wrongly flagged.

**How to say it:** "On the kind of video it learned from, it meets our targets. On footage that is
blurry, compressed or simply different, it doesn't yet, and we measured exactly how much. That's why
every report prints the error rate that applies to the file, instead of one big accuracy number."

**"Frozen" means two things:**
- *Frozen models*: the big pretrained networks are used unchanged (see above).
- *Frozen results*: on 26 Nov we locked the test results, and a test fails if anyone edits them.
  Every later test (blur, compression, low light, the new voice model) has its own file and a plan
  written before it ran. This stops anyone from adjusting the model until the test numbers look
  good, which is the most common way detectors end up overstating their accuracy.

**What would raise accuracy next:** retraining the face model on blurred, compressed and dark video,
and the voice model on more phone audio, each with a test plan written first.

## Built on

```
phone / laptop --HTTPS--> CloudFront --HTTP, port 8000--> EC2 server (Ubuntu 22.04)
                           adds a secret header           FastAPI + uvicorn (Python)
                                                          PyTorch (CPU), Transformers, OpenCV, ffmpeg
                                                          reports on an encrypted disk
```

| Part | What we used | Why |
|---|---|---|
| Web server | Python, FastAPI, uvicorn | One language for the models and the web; FastAPI handles uploads and streaming well |
| Pages | HTML made on the server, plain CSS and about 500 lines of plain JavaScript | No framework or build step; fast on phones; every page still works without JavaScript |
| Models | PyTorch, Hugging Face Transformers, OpenCV (YuNet), NumPy, scikit-learn for training | Standard tools; the pretrained networks are pinned to exact versions |
| Media | ffmpeg and ffprobe | Reading every format, frame extraction, audio decoding, the playable copies |
| Hosting | AWS: one EC2 c6i.xlarge (4 CPUs, 8 GB) behind CloudFront | CloudFront gives HTTPS and a public address; the server has no public ports of its own |
| Secrets | AWS SSM Parameter Store | Login hashes and keys are never in the code |
| Management | AWS Systems Manager | No SSH and no key pairs; updates are pushed with `deploy/deploy_demo.py update` |
| Training | AWS g5.xlarge GPU machines, one job each | Paid by the hour, shut down automatically |
| Tests | pytest (167 tests) on Python 3.10, 3.12 and 3.13 in GitHub Actions on every change | Includes a test that fails if the locked results change |

## Security and privacy

- **HTTPS** from the browser to CloudFront. CloudFront to the server is plain HTTP inside AWS. That
  is a known gap; a real deployment would add a certificate on the server.
- **The server only accepts CloudFront.** Its firewall allows port 8000 only from CloudFront's
  addresses, and the app also checks a secret header that only our CloudFront distribution adds.
- **Passwords** are stored as PBKDF2 hashes. Sessions are signed cookies, unreadable by scripts on
  the page, sent only over HTTPS and only to this site. They last one hour.
- **Rate limits:** sign-in locks an address out after 5 failures in 15 minutes; guests get 6
  analyses an hour.
- **Pages** carry a strict Content-Security-Policy (no outside scripts or inline scripts) and cannot
  be put inside another site's frame.
- **Data:** no DPS or real case media was ever used. On the demo, files and reports are deleted after
  24 hours. The disk is encrypted.
- **What it does not have yet:** separate case access per user, malware scanning of uploads, and a
  signed-off examiner workflow. `docs/aws-deployment-design.md` lists what a real DPS deployment
  would add.

## Forensic standards, in plain terms

- **SWGDE** (Scientific Working Group on Digital Evidence) publishes best practices for digital
  evidence. We follow 18-V-001 for handling video (fingerprint the original, work on a verified copy,
  log everything) and 18-Q-002 section 5 for what an examination report must contain (request,
  items examined, methods, results, opinions, disposition, authorisation). The report has a section
  for each.
- **LEVA** (Law Enforcement and Emergency Services Video Association) sets training and practice
  standards for forensic video analysts. The report's structure and wording are designed with
  those standards in mind.
- **Why no verdict:** a forensic report gives findings and their known error rates; the
  conclusion belongs to a qualified examiner, who signs it. Reports here are marked unsigned.

## Words you may be asked about

| Word | Meaning |
|---|---|
| SHA-256 | A 64-character fingerprint of a file. Change one bit of the file and the fingerprint changes completely. |
| Working copy | A verified copy that all analysis runs on, so the original evidence is never touched |
| Audit log | An append-only record of every step, with timestamps and fingerprints |
| False-positive rate | The share of real files wrongly flagged |
| Accuracy | The share of all files, real and fake, given the right result |
| AUC | How well a model ranks fakes above reals, from 0.5 (a coin flip) to 1.0 (perfect), at any cut-off |
| 95% confidence interval | The range the true rate is very likely in, given how many files were tested |
| Calibration / Platt scaling | Mapping a classifier's raw output to a 0-1 score using validation data |
| Frozen backbone | A pretrained network used without changing it; only a small classifier is trained on top |
| CLIP | OpenAI's image model, trained to match images with their captions |
| wav2vec2 XLS-R | Meta's speech model, trained on many languages without transcripts |
| ASVspoof | The standard academic benchmark for detecting spoofed or synthetic voices |
| FaceForensics++, DFD, Celeb-DF, RTFS-10k, SDFVD | Public deepfake video datasets |
| In-the-Wild | Real and fake speech of public figures, from the internet |
| Validation set | Data used to tune choices; never the test data |
| Test set | Data scored once, at the end, to measure the model |

## Where to find things

| What | Where |
|---|---|
| Demo clips and the morning check (retired demo) | `docs/demo-pack.md` |
| All the error rates | `docs/validation-statement.md` |
| Server code | `backend/web.py` (pages and routes), `backend/pipeline.py` (the analysis steps) |
| Models | `backend/video_clip.py`, `backend/audio_trained.py`, `models/` |
| Deployment | `deploy/deploy_demo.py`, `docs/aws-deployment-design.md` |
