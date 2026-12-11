# Limitations and disclaimer

This PoC was developed within a limited timeline and controlled environment. It may contain simplified workflows, mock integrations, limited testing coverage, and prototype user interfaces.

This repository contains code and supporting materials developed as part of a Mississippi Artificial Intelligence Innovation Hub Proof of Concept project. The contents are provided for prototype demonstration purposes. They are not production ready by default and may include simplified workflows, incomplete security guardrails, placeholder integrations, or reduced controls appropriate only for a Proof-of-Concept environment. The repository should not be used with production data or in production environments without additional architecture, security, privacy, testing, and stakeholder review.

## What the PoC does not claim

- That any file is authentic or fake. Reports give observations and scores, not verdicts, and stay unsigned until a qualified examiner completes them.
- That a score is a probability that a file is fake.
- That it has been validated for forensic or courtroom use. No examiner has reviewed the method, and no DPS media, body-camera footage or modern voice-cloning system has been tested.
- That it meets the proposal's accuracy and false-positive targets in general. It meets them as point estimates only on video like its training sources. See [testing.md](testing.md).

## Technical limits

- **Unfamiliar video.** On a dataset it never saw, 70% of real videos were wrongly flagged. A flag on footage unlike the training data is a reason to look closer, not evidence.
- **Degraded video.** Compression, blur and low light raise false flags sharply. In low light the face step often finds no face, and "not flagged" then carries almost no information.
- **Voice.** About 16-19% of real speech was wrongly flagged on the fresh test sets after retraining, and 71% of real GSM mobile-phone audio. The target was under 10%.
- **Coverage.** Voice scores up to 16 windows (about 64 seconds) of a file; a long recording is only partly covered. Video scores 7 to 8 frames. Long-file timing and coverage were not measured.
- **Adversarial robustness** was not tested. Anyone who knows how the detector works may be able to evade it.
- **Photos, live streams and other languages** are not supported or not tested. Most voice data was English.
- **Statement-versus-media consistency checking** is an interface stub (`backend/consistency.py`), not an implementation.
- **Standards.** Reports follow the structure of SWGDE 18-Q-002 and some 18-V-001 practices (`docs/report-standards-checklist.md`). No certification or accreditation is claimed. LEVA publishes no deepfake-report standard that the team could find.
- **Blink and facial-region signals** were measured and found uninformative; they are not used.

## Security and operations limits

- One login realm, no per-user case separation, no malware scanning, no multi-factor sign-in, no encryption at rest beyond what the host provides, and no write-once storage for the audit log (the log is append-only by design, not by enforcement).
- The sandbox ran on AWS for demonstration only. That account is closed. A DPS-grade design is described in `docs/aws-deployment-design.md` and was not built.
- Dependencies and models are pinned to the versions used in 2026. No dependency vulnerability review is documented.

## Fragile or hard-coded areas to fix first

1. The 0.5 cut-off is fixed on clean studio-quality data; an operating point fitted on validation data from the intended footage is needed before any use.
2. Training and benchmark scripts assume the team's directory layout under `data/` and a GPU for large runs.
3. `scripts/local_demo.py`, `scripts/demo_pack.py`, `scripts/rehearse_demo.mjs` and `deploy/` depend on the retired cloud demo.
4. Older run records in `docs/benchmarks/runs/` include logs from the team's laptop and cloud instances.
