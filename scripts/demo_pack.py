"""The Showcase demo pack (docs/demo-pack.md): a few clips with known results, and a
check that runs them through a DeepTrace service exactly as the upload page does.

  build  [--sdfvd DIR] [--speech DIR] --out PACK
         writes the clips it has sources for, then PACK/manifest.json with each file's
         SHA-256, source, licence and expected result
  check  --url URL --user NAME --password-file FILE PACK
         uploads each clip, waits for its report and compares the result with the
         manifest; exits 1 on any difference

The video clips come from SDFVD (CC BY 4.0) and are chosen from the frozen post-freeze
run records: the real and the fake clip whose scores are nearest the median of their
class among correctly scored clips, so neither is a best case. The speech clips are
codec-check clips: the real LibriSpeech clip (CC BY 4.0) of 10 s or more nearest the median
of the correctly scored ones, and the longest macOS text-to-speech clip made by the team.
"""
import argparse, hashlib, http.cookiejar, json, shutil, subprocess, sys, time, urllib.parse, urllib.request, uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_eval_manifests import VIDEO, _audio_condition  # noqa: E402  the evaluation's own degradations

SDFVD = ("SDFVD (Mendeley Data, DOI 10.17632/bcmkfgct2s.1)", "CC BY 4.0")
LIBRI = ("LibriSpeech (codec-check clip 02)", "CC BY 4.0")
TTS = ("macOS text-to-speech, made by the team (codec-check clip 16)", "team's own")
FLAG, CLEAR = "flagged_at_fixed_0.5", "not_flagged"
# file, source kind, source path, condition, expected band, what it shows
CLIPS = [
    ("01-real-face.mp4", "sdfvd", "real/v47.mp4", "original", CLEAR,
     "A real face: the trained video model scores it low (0.0034 in run a32cecc3)."),
    ("02-fake-face.mp4", "sdfvd", "fake/vs53.mp4", "original", FLAG,
     "A face swap: flagged (0.998 in the same run)."),
    ("03-real-face-motion-blur.mp4", "sdfvd", "real/v47.mp4", "motion_blur", FLAG,
     "The same real face with motion blur is wrongly flagged (0.987); the report's field-conditions "
     "note says why such a flag is weak."),
    ("04-real-face-low-light.mp4", "sdfvd", "real/v47.mp4", "low_light_noise", CLEAR,
     "The same real face in low light: the score rises from 0.004 to 0.403, close to the line, and "
     "the report's field-conditions note says low light makes the result unreliable."),
    ("05-real-voice.wav", "speech", "real/02.flac", "original", CLEAR,
     "Real read speech (12.5 s): the trained voice model scores it low (0.020 in the codec check)."),
    ("06-synthetic-voice.wav", "speech", "tts/16.aiff", "original", FLAG,
     "Text-to-speech: flagged (every TTS clip scored 1.0 in the codec check)."),
    ("07-real-voice-room-echo.wav", "speech", "real/02.flac", "echo", FLAG,
     "The same real speech with room echo is wrongly flagged, as 99% of real In-the-Wild clips "
     "were; the report warns that an audio flag is weak evidence on its own."),
]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def build(a):
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    roots = {"sdfvd": a.sdfvd, "speech": a.speech}
    for name, kind, src, cond, _, _ in CLIPS:
        if not roots[kind]:
            continue
        src, dst = Path(roots[kind]) / src, out / name
        if kind == "sdfvd" and cond == "original":
            shutil.copyfile(src, dst)  # unchanged, so its hash matches the run record
        elif kind == "sdfvd":
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), *VIDEO[cond], "-an", str(dst)], check=True)
        elif cond == "original":  # the upload page takes WAV, not FLAC or AIFF
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-c:a", "pcm_s16le", str(dst)], check=True)
        else:
            _audio_condition(cond, src, dst.with_suffix(""), seed=0)
        print("wrote", dst)
    rows = []
    for name, kind, src, cond, expect, shows in CLIPS:
        if (out / name).exists():
            source, licence = SDFVD if kind == "sdfvd" else LIBRI if src.startswith("real") else TTS
            rows.append({"file": name, "sha256": sha256(out / name), "source": source, "source_file": src,
                         "licence": licence, "condition": cond, "expect": expect, "shows": shows})
    (out / "manifest.json").write_text(json.dumps(rows, indent=1) + "\n")
    print(len(rows), "clips in", out / "manifest.json")


def _multipart(fields: dict, path: Path):
    b = uuid.uuid4().hex
    parts = [f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode() for k, v in fields.items()]
    parts.append(f'--{b}\r\nContent-Disposition: form-data; name="media"; filename="{path.name}"\r\n'
                 f'Content-Type: application/octet-stream\r\n\r\n'.encode() + path.read_bytes() + b"\r\n")
    return b"".join(parts) + f"--{b}--\r\n".encode(), f"multipart/form-data; boundary={b}"


def check(a):
    url, pack = a.url.rstrip("/"), Path(a.pack)
    rows = json.loads((pack / "manifest.json").read_text())
    web = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    form = urllib.parse.urlencode({"username": a.user, "password": Path(a.password_file).read_text().strip()})
    page = web.open(url + "/login", form.encode(), timeout=30).read().decode()
    if "Sign-in failed" in page or "Sign in</h1>" in page:
        sys.exit("sign-in failed")
    bad = 0
    print(f"{'file':32} {'expected':22} {'result':22} {'score':>6}  modules")
    for i, r in enumerate(rows, 1):
        path = pack / r["file"]
        if sha256(path) != r["sha256"]:
            print(f"{r['file']:32} file changed since the pack was built"); bad += 1; continue
        body, ctype = _multipart({"case_id": f"DEMO-{i:02d}", "organization": "DeepTrace demo pack",
                                  "request_purpose": "Showcase demo check"}, path)
        req = urllib.request.Request(url + "/analyze?mode=async", body, {"Content-Type": ctype})
        status = json.loads(web.open(req, timeout=120).read())["status_url"]
        t0 = time.time()
        while True:
            job = json.loads(web.open(url + status, timeout=30).read())
            if job["state"] != "running" or time.time() - t0 > 600:
                break
            time.sleep(2)
        if job["state"] != "done":
            print(f"{r['file']:32} {r['expect']:22} {job['state']}: {job.get('error')}"); bad += 1; continue
        rep = json.loads(web.open(url + job["report_url"] + ".json", timeout=30).read())
        conf = rep["confidence"]
        ok = conf["decision_band"] == r["expect"]
        bad += not ok
        score = "" if conf.get("overall_score") is None else f"{conf['overall_score']:.3f}"
        print(f"{r['file']:32} {r['expect']:22} {conf['decision_band']:22} {score:>6}  "
              f"{','.join(conf.get('headline_modules') or []) or '-'}  {'ok' if ok else 'DIFFERENT'}  "
              f"{time.time() - t0:.0f}s  {url}{job['report_url']}")
    print("all clips gave the expected result" if not bad else f"{bad} clip(s) differ")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build"); b.add_argument("--sdfvd"); b.add_argument("--speech"); b.add_argument("--out", required=True)
    c = sub.add_parser("check"); c.add_argument("--url", required=True); c.add_argument("--user", required=True)
    c.add_argument("--password-file", required=True); c.add_argument("pack")
    a = ap.parse_args()
    build(a) if a.cmd == "build" else check(a)
