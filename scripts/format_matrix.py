"""End-to-end format matrix: MP4, MOV, AVI, MP3, WAV, M4A.

Two kinds of inputs, both labelled in the output:
  A. SYNTHETIC-TEST clips made by ffmpeg lavfi (test pattern + sine tone).
     They contain no face and no speech; they prove ingest, decode, scoring
     and report work for each container. They say nothing about accuracy.
  B. TRANSCODED clips: one real and one fake SDFVD development video
     re-muxed/re-encoded into each video container (and its audio into each
     audio format). Used to check that the scores stay in the same decision
     band across containers. Not a test set; SDFVD is development data.
     Skipped, and marked so, when data/raw/sdfvd is not on this machine.
  C. SPEECH clips (optional): one real and one synthetic speech recording,
     each muxed under a test pattern into every video container and
     re-encoded into every audio format, so the trained audio model is
     checked across containers. Not a test set.
Writes docs/format-matrix.md. Usage:
  python scripts/format_matrix.py [--speech-real REAL.wav --speech-fake FAKE.wav]
"""
import argparse, json, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend.pipeline import analyze  # noqa: E402

VIDEO = {"mp4": ["-c:v", "libx264", "-c:a", "aac"], "mov": ["-c:v", "libx264", "-c:a", "aac"],
         "avi": ["-c:v", "mpeg4", "-c:a", "mp3"]}
AUDIO = {"mp3": ["-c:a", "libmp3lame"], "wav": ["-c:a", "pcm_s16le"], "m4a": ["-c:a", "aac"]}


def ff(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True, timeout=300)


def run(path, label, rows):
    t = time.time()
    try:
        r = analyze(path, {"case_id": "FORMAT-TEST"}, tmp / "reports")
        c = r["confidence"]
        rows.append((label, path.suffix[1:], "PASS", r["modules_used"], c["overall_score"],
                     c["decision_band"], round(time.time() - t, 1), ""))
    except Exception as e:
        rows.append((label, path.suffix[1:], "FAIL", [], None, "", round(time.time() - t, 1),
                     f"{type(e).__name__}: {e}"[:120]))


def main():
    global tmp
    ap = argparse.ArgumentParser()
    ap.add_argument("--speech-real", type=Path, help="a real speech recording for group C")
    ap.add_argument("--speech-fake", type=Path, help="a synthetic speech recording for group C")
    a = ap.parse_args()
    tmp = Path(tempfile.mkdtemp())
    rows = []
    for ext, codec in VIDEO.items():
        p = tmp / f"synthetic_test.{ext}"
        ff("-f", "lavfi", "-i", "testsrc=duration=4:size=320x240:rate=25",
           "-f", "lavfi", "-i", "sine=frequency=440:duration=4", *codec, "-shortest", str(p))
        run(p, "A synthetic-test (no face)", rows)
    for ext, codec in AUDIO.items():
        p = tmp / f"synthetic_test.{ext}"
        ff("-f", "lavfi", "-i", "sine=frequency=440:duration=4", *codec, str(p))
        run(p, "A synthetic-test (tone)", rows)
    sd = ROOT / "data" / "raw" / "sdfvd"
    for kind in ("real", "fake"):
        src = next((sd / kind).glob("*.mp4"), None)
        if src is None:
            rows.append((f"B transcoded SDFVD {kind}", "all", "SKIP", [], None, "", 0,
                         "data/raw/sdfvd not on this machine"))
            continue
        for ext, codec in VIDEO.items():
            p = tmp / f"sdfvd_{kind}.{ext}"
            ff("-i", str(src), "-t", "6", *codec, str(p))
            run(p, f"B transcoded SDFVD {kind}", rows)
        for ext, codec in AUDIO.items():
            p = tmp / f"sdfvd_{kind}_audio.{ext}"
            try:
                ff("-i", str(src), "-t", "6", "-vn", *codec, str(p))
            except subprocess.CalledProcessError:
                rows.append((f"B transcoded SDFVD {kind}", ext, "SKIP", [], None, "", 0, "source has no audio"))
                continue
            run(p, f"B transcoded SDFVD {kind} audio", rows)
    for kind, src in (("real", a.speech_real), ("synthetic", a.speech_fake)):
        if src is None:
            continue
        for ext, codec in VIDEO.items():
            p = tmp / f"speech_{kind}.{ext}"
            ff("-f", "lavfi", "-i", "testsrc=duration=6:size=320x240:rate=25", "-i", str(src),
               *codec, "-shortest", str(p))
            run(p, f"C {kind} speech under test pattern", rows)
        for ext, codec in AUDIO.items():
            p = tmp / f"speech_{kind}.{ext}"
            ff("-i", str(src), *codec, str(p))
            run(p, f"C {kind} speech", rows)
    out = ["# Format matrix (measured on this machine)", "",
           "All rows run the full path: ingest, working copy, analysis, scoring, report. "
           "Rows labelled A are ffmpeg test patterns with no face and prove the container path only. "
           "Rows labelled B reuse SDFVD development clips and are not a test set. "
           "Rows labelled C are one real and one synthetic speech clip (LibriSpeech and macOS text-to-speech "
           "when run for the docs), not a test set.", "",
           "| Input | Format | Result | Modules | Score | Band | Seconds | Note |",
           "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        out.append("| " + " | ".join(str(x) for x in r) + " |")
    n_pass = sum(1 for r in rows if r[2] == "PASS")
    out += ["", f"Passed {n_pass} of {len(rows)} rows."]
    (ROOT / "docs" / "format-matrix.md").write_text("\n".join(out), encoding="utf-8")
    print("\n".join(out))


if __name__ == "__main__":
    main()
