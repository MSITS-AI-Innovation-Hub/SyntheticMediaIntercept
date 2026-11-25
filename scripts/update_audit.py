"""One-off: refresh status/evidence cells of docs/proposal-gap-audit.md (2026-11-25)."""
from pathlib import Path
p = Path(__file__).resolve().parents[1] / "docs" / "proposal-gap-audit.md"
rows = {
"| 1 |": "| 1 | Audio and video analysis for MP4, MOV, AVI, MP3, WAV, M4A | **Partly met** | `scripts/format_matrix.py` ran every format through the pipeline: 12 of 18 cases pass, 6 skipped (docs/format-matrix.md). Audio scoring is still the heuristic until the ASVspoof model is integrated. | Generate labelled ASVspoof-derived clips for MP3/WAV/M4A and rerun the matrix once the audio model is in. |",
"| 2 |": "| 2 | Video: GAN artifacts, facial-region inconsistencies, unnatural blinking | **Partly met** | GAN-artifact detection is done by the trained model (frozen CLIP ViT-L/14 multi-layer head, week5-status.md section 9). Blink and facial-region features were implemented and **measured on 438 validation videos: AUC 0.36-0.62 for blinks, 0.49-0.53 for boundary/sharpness/left-right** (docs/face-signals-eval.md). They are uninformative, so they are not used for scoring. | Not claimed as detection methods. May appear in the report as labelled informational fields only. |",
"| 4 |": "| 4 | Confidence, flagged anomalies, structured report aligned with LEVA and SWGDE | **Partly met** | Report v3.0 maps SWGDE 18-Q-002 content sections and 18-V-001 v1.1 practices (hashing, working copy, inconclusive outcome); human-only fields are `NOT_PROVIDED`. LEVA publishes no deepfake-report standard that I could find, so alignment is limited to its acquisition/documentation practices. See docs/report-standards-checklist.md. | Check a generated report against the checklist, add a unit test, get a qualified examiner to review. Not validated for forensic use. |",
"| 5 |": "| 5 | Web interface for upload and result retrieval, using the best trained model | **Met (prototype)** | Pipeline default is the trained CLIP head (falls back to CNN, then heuristic). Web service has login, upload, report download. Full path upload to report smoke-tested locally and on the demo. Audio still heuristic. | Swap in the trained audio model when ready. |",
"| 7 |": "| 7 | Sandboxed web deployment for authorized DPS staff | **Partly met** | Demo deployed (CloudFront to one EC2, app login, no DPS media). DPS-grade private design written in docs/aws-deployment-design.md (private subnets, ALB, MFA identity provider, KMS, Object Lock, WAF, GuardDuty). The demo is not DPS-grade. | DPS review and approval needed before any real media. Teardown: `python deploy/deploy_demo.py down`. |",
}
out = []
for line in p.read_text(encoding="utf-8").splitlines():
    for k, v in rows.items():
        if line.startswith(k):
            line = v
    out.append(line)
txt = "\n".join(out) + "\n"
txt = txt.replace("Audit date: 2026-11-24.", "Audit date: 2026-11-24, updated 2026-11-25.")
p.write_text(txt, encoding="utf-8")
print("updated")
