# DeepTrace PoC — Revised Design

**Version:** 2.0 — revised October 14, 2026, after the DPS kickoff meeting.
**Supersedes:** the September proposal's Sections 2–6 where they conflict (see changelog below).
**Team:** Synthetic Media Intercept (Pramish Pandey, Sameen Chand, Nischit Sharma).

## Changelog — what the meeting changed

1. **Reports are trial exhibits, not advisory-only triage.** The proposal described outputs as "strictly advisory and not meant for legally admissible forensic certification." DPS confirmed the reports **are introduced in trials in court**. Every output must now be built to survive defense challenge: known error rates, documented validation methodology, standards-based procedures (Daubert considerations).
2. **Audit trail is core architecture.** DPS requires a full audit trail of stored media. Chain of custody (ingest hash, processing steps, model versions, analyst actions) is designed in from day one, not added later.
3. **Confidence score headline, evidence beneath.** DPS asked for a confidence score as the primary output. The score is the top layer; beneath it sits the per-segment anomaly breakdown (what was found, where, how it fed the score). Scores must be **calibrated** — a reported 87% must mean 87%.
4. **Tiered reports.** Two views of one report: plain-language summary for non-technical investigators ("cop friendly"), and a granular technical layer for proficient users (analysts who may testify). Both LEVA/SWGDE-aligned; the report is disclosable to prosecution and defense alike.
5. **Statement-vs-media consistency checking — hook in PoC, engine in Phase 2.** DPS confirmed they want officer statements cross-checked against media analysis (named examples: time, temperature, metadata cross-checks). The PoC includes the **hook**: officer context fields at upload and a defined consistency-check module interface. The full NLP claim-extraction engine is Phase 2.
6. **Validation is the critical path.** Benchmarking methodology — accuracy, false-positive rate with confidence intervals, calibration curves — documented to an evidentiary standard. Ryan Gholson (Results Validator) validates the methodology, not just the numbers.
7. **Timeline re-baselined.** The proposal's calendar dates (09/07–10/26) are stale. The PoC is now a 6-week sprint from the October 14 kickoff to the Showcase (date to be confirmed).

## PoC scope (revised)

### In scope

- **Web upload** with optional officer context fields (claimed source, device, conditions, free-text notes) + SHA-256 hashing at ingest + append-only audit log entry.
- **Video analysis module:** GAN artifact analysis, facial region inconsistencies, unnatural blinking. Outputs per-segment findings with anomaly types and locations.
- **Audio analysis module:** mel-spectrogram analysis, vocoder artifact identification, voice synthesis patterns. Outputs per-segment findings.
- **Confidence scoring:** calibrated file-level score with per-anomaly contribution breakdown.
- **Report generator:** two-tier output (plain-language summary + granular technical detail), LEVA/SWGDE-aligned, complete and neutral for disclosure to both sides.
- **Consistency-check interface (stub):** accepts officer statements, defines the cross-check contract (time / temperature / metadata). Not implemented in PoC — the interface signals the roadmap.
- **Benchmark harness:** FaceForensics++ (video) and ASVspoof (audio); reports accuracy, false-positive rate, and calibration; methodology documented for validation.

### Out of scope (Phase 2+)

- Full NLP statement parsing and automated contradiction engine.
- Real-time processing (PoC is batch).
- Statewide multi-agency deployment.
- Any DPS sample media beyond de-identified/synthesized PoC data.

### Architecture requirements (new)

- **Audit log service:** append-only, recording ingest, every processing step, model version per file, and report generation events.
- **Model registry:** which model version and parameters produced each score.
- **Versioned report schema:** LEVA/SWGDE fields pinned per report version so exhibits are reproducible.

### Work split (roles unchanged, emphasis shifted)

- **Pramish (Backend & Data):** processing pipeline, audit trail service, model integration, calibration.
- **Sameen (Frontend & AI):** dashboard, two-tier report generator — now on the critical path.
- **Nischit (Full-stack & Integration):** system integration, benchmark harness and validation methodology documentation — now on the critical path.

### Risks (updated)

- Uncalibrated scores in trial exhibits mislead the court → calibration curves are a deliverable, not a stretch goal.
- False positives carry courtroom consequences → report FPR with confidence intervals, not point estimates.
- Scope creep from the consistency engine → stub interface only; engine is explicitly Phase 2.
- Sourcing representative test data without touching real case evidence → de-identified/synthesized DPS samples plus public datasets only.
