"""Smoke test: generate synthetic media with ffmpeg, run the pipeline,
assert report structure. Run from the repo root: python3 tests/test_pipeline.py
This proves the pipeline runs end to end. It does NOT validate detection
accuracy: the test media is neither labelled real nor labelled fake.
"""
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from backend.pipeline import analyze


def main():
    with tempfile.TemporaryDirectory() as tmp:
        tmp = Path(tmp)
        wav = tmp / "tone.wav"
        mp4 = tmp / "clip.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi",
                        "-i", "sine=frequency=440:duration=3", str(wav)], check=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi",
                        "-i", "testsrc=duration=3:size=320x240:rate=10",
                        "-f", "lavfi", "-i", "sine=frequency=440:duration=3",
                        "-shortest", str(mp4)], check=True)
        for media in (wav, mp4):
            result = analyze(media, {"claimed_source": "smoke test"}, tmp / "reports")
            conf = result["confidence"]
            assert conf["overall_score"] is not None
            # Trained models run where torch and weights are installed; otherwise
            # the heuristics run and the score must say it is uncalibrated.
            trained = "trained" in conf["module_kind"].values()
            assert (conf["calibration_status"] == "uncalibrated_poc_score") != trained
            assert Path(result["files"]["report_json"]).exists()
            assert Path(result["files"]["audit_log"]).exists()
            print(f"{media.name}: score={conf['overall_score']} band={conf['decision_band']} "
                  f"modules={result['modules_used']} findings={result['findings_count']}")
    print("smoke test passed")


if __name__ == "__main__":
    main()
