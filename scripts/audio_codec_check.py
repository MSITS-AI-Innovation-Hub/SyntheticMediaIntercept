"""Codec check for the audio model: how often real and synthetic speech are flagged
after re-encoding as WAV, AAC and MP3 (docs/week5-status.md section 11).

Scores go through backend/audio_trained.py exactly as in the pipeline (windows,
mean logit, the head in models/), so the check measures what a report would say.
The MP3 "unreliable" flag is ignored here: this measures the raw score.

  python scripts/audio_codec_check.py --real DIR --fake DIR --out codec_check.json
"""
import argparse, json, subprocess, sys, tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from backend import audio_trained  # noqa: E402

FORMATS = {"wav": ["-c:a", "pcm_s16le"], "aac_128k.m4a": ["-c:a", "aac", "-b:a", "128k"],
           "mp3_128k.mp3": ["-c:a", "libmp3lame", "-b:a", "128k"],
           "mp3_64k.mp3": ["-c:a", "libmp3lame", "-b:a", "64k"]}


class _NoAudit:
    def record(self, *a, **k):
        return {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--real", type=Path, required=True)
    ap.add_argument("--fake", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    files = {"real": sorted(p for p in a.real.iterdir() if p.is_file()),
             "synthetic": sorted(p for p in a.fake.iterdir() if p.is_file())}
    head = audio_trained.info()["head_sha256"]
    result = {"head_sha256": head, "n_real": len(files["real"]), "n_synthetic": len(files["synthetic"]),
              "threshold": 0.5, "formats": {}}
    with tempfile.TemporaryDirectory() as tmp:
        for name, codec in FORMATS.items():
            scores = {}
            for kind, paths in files.items():
                scores[kind] = []
                for i, src in enumerate(paths):
                    dst = Path(tmp) / f"{kind}{i}.{name.rsplit('.', 1)[-1]}"
                    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), *codec, str(dst)], check=True)
                    scores[kind].append(audio_trained.analyze_audio_trained(dst, _NoAudit())["audio_score"])
            real, fake = scores["real"], scores["synthetic"]
            result["formats"][name] = {
                "real_flagged": sum(s >= 0.5 for s in real), "synthetic_flagged": sum(s >= 0.5 for s in fake),
                "real_scores": [round(s, 4) for s in real], "synthetic_scores": [round(s, 4) for s in fake]}
            print(name, result["formats"][name]["real_flagged"], "/", len(real), "real flagged;",
                  result["formats"][name]["synthetic_flagged"], "/", len(fake), "synthetic flagged", flush=True)
    a.out.write_text(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
