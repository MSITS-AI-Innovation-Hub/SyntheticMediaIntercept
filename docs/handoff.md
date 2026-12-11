# Handoff

For a future team or agency picking this PoC up. Read [limitations.md](limitations.md) first.

## Where things stand (December 2026)

- A working local pipeline and web interface that score video and voice files, produce a two-tier report and keep a chain-of-custody log.
- Measured results on public datasets, all recorded with their run records, split lists and confidence intervals. The proposal targets (accuracy at least 85%, under 10% of real files wrongly flagged) are met as point estimates only on video like the training data, and not on unfamiliar or degraded video or on real-world voice recordings.
- No real DPS media was used. No examiner has reviewed the method.

## Recommended next steps (in order)

| Priority | Step | Why |
|---|---|---|
| High | Obtain DPS-approved, de-identified recordings that look like real evidence (body camera, phone, CCTV, call audio) and fit the operating point on validation data from them | Both models lose reliability on degraded or unfamiliar recordings; no single threshold fits all sources |
| High | Retrain the video model on blurred, compressed and dark footage and the voice model on more phone and real-world audio, each under a protocol written first | Largest measured gaps |
| High | Test on newer deepfake generators and on attempts to evade the detector | Current tests use older public datasets and no adversarial testing |
| Medium | Have a qualified examiner review the method, the report layout and the error-rate wording | Required before any use in casework |
| Medium | Security, privacy and accessibility review, a managed identity provider, per-user case separation, and write-once audit storage | The PoC has one login realm and none of these |
| Medium | Time and cover long files; add queueing for volume | Voice scores about 64 seconds per file; no load testing was done |
| Low | Implement statement-versus-media consistency checks | Stubbed only |

## How to continue the work

1. Set up and run the tests ([setup.md](setup.md)).
2. Read the evaluation method ([testing.md](testing.md)) and keep its rules: write the protocol first, fix the model and threshold on training and validation data, score test sets once, report every result.
3. New results go in as new dated entries. The 2026-11-26 results are frozen and a test enforces it.
4. Model files are described in `models/registry.json`. Retrained heads should be added there with their hashes.

## Repository review notes for Hub staff

- The folder layout differs from the baseline names (mapping in the README). It was kept to avoid breaking imports, tests and the recorded commands.
- The retired AWS sandbox (`deploy/`, `docs/aws-deployment-design.md`, `docs/live-demo-guide.md`, `docs/demo-pack.md`) is kept as reference. Account identifiers, bucket names and the demo address were replaced with placeholders, in current files and in history.
- Items that would benefit from Hub confirmation before wider promotion: the license text and copyright line, whether the small trained heads in `models/` may be redistributed given the training datasets' terms, and whether the per-file score records in `docs/benchmarks/runs/` are acceptable to publish.
