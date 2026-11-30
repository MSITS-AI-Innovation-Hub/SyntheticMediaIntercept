"""Manifests and degraded copies for the post-freeze evaluation
(docs/post-freeze-evaluation-protocol.md).

  itw      --root DIR                         In-the-Wild meta.csv -> DIR/manifest.csv
  asv21df  --keys trial_metadata.txt --n 20000 --seed 0 [--skip K] --out DIR
                                              (--skip K takes the next N after the first K of the
                                              same shuffle, so samples never overlap)
  asv21la  --keys trial_metadata.txt --n 20000 --seed 0 --out DIR
                                              uniform sample of the eval subset -> DIR/manifest.csv
                                              and DIR/members.txt (tar members to extract)
  sample   --manifest M --n N --seed S --out M2
  degrade  --manifest M --kind video|audio --out DIR
                                              every condition -> DIR/<condition>/manifest.csv
"""
import argparse, csv, os, random, subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np

SR = 16000
VIDEO = {
    "original": None,
    "480p_crf30": ["-vf", "scale=-2:480", "-c:v", "libx264", "-crf", "30"],
    "360p_crf38": ["-vf", "scale=-2:360", "-c:v", "libx264", "-crf", "38"],
    "low_light_noise": ["-vf", "eq=brightness=-0.25:gamma=0.6,noise=alls=20:allf=t", "-c:v", "libx264", "-crf", "23"],
    "motion_blur": ["-vf", "tmix=frames=5", "-c:v", "libx264", "-crf", "23"],
    "15fps": ["-vf", "fps=15", "-c:v", "libx264", "-crf", "23"],
}
AUDIO = ("telephone_8k", "noise_10db", "echo", "opus_16k")


def read_rows(path):
    return list(csv.DictReader(open(path, newline="", encoding="utf-8-sig")))


def write_rows(path, rows, fields):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=fields); w.writeheader(); w.writerows(rows)


def itw(a):
    root = Path(a.root)
    rows = [{"path": r["file"], "label": 1 if r["label"].strip() == "spoof" else 0, "speaker": r["speaker"]}
            for r in read_rows(root / "meta.csv")]
    assert {r["label"] for r in rows} == {0, 1}
    write_rows(root / "manifest.csv", rows, ["path", "label", "speaker"])
    print("in-the-wild", len(rows), "clips,", sum(r["label"] for r in rows), "spoof")


def asv21df(a):
    # speaker trial codec source attack label trim subset vocoder ...
    rows = []
    for line in open(a.keys):
        t = line.split()
        if len(t) >= 9 and t[7] == "eval":
            assert t[5] in ("bonafide", "spoof"), t
            rows.append({"path": f"ASVspoof2021_DF_eval/flac/{t[1]}.flac", "label": int(t[5] == "spoof"),
                         "codec": t[2], "source": t[3], "attack": t[4], "vocoder": t[8]})
    random.Random(a.seed).shuffle(rows)
    rows = sorted(rows[a.skip:a.skip + a.n], key=lambda r: r["path"])
    out = Path(a.out)
    write_rows(out / "manifest.csv", rows, ["path", "label", "codec", "source", "attack", "vocoder"])
    (out / "members.txt").write_text("".join(r["path"] + "\n" for r in rows))
    print("asvspoof2021 DF eval sample", len(rows), "of eval subset; spoof", sum(r["label"] for r in rows))


def asv21la(a):
    # speaker trial codec transmission attack label trim subset
    rows = []
    for line in open(a.keys):
        t = line.split()
        if len(t) >= 8 and t[7] == "eval":
            assert t[5] in ("bonafide", "spoof"), t
            rows.append({"path": f"ASVspoof2021_LA_eval/flac/{t[1]}.flac", "label": int(t[5] == "spoof"),
                         "codec": t[2], "transmission": t[3], "attack": t[4]})
    random.Random(a.seed).shuffle(rows)
    rows = sorted(rows[:a.n], key=lambda r: r["path"])
    out = Path(a.out)
    write_rows(out / "manifest.csv", rows, ["path", "label", "codec", "transmission", "attack"])
    (out / "members.txt").write_text("".join(r["path"] + "\n" for r in rows))
    print("asvspoof2021 LA eval sample", len(rows), "of eval subset; spoof", sum(r["label"] for r in rows))


def sample(a):
    rows = read_rows(a.manifest)
    random.Random(a.seed).shuffle(rows)
    write_rows(Path(a.out), sorted(rows[:a.n], key=lambda r: r["path"]), list(rows[0].keys()))


def _decode(path):
    out = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-f", "f32le", "-ac", "1", "-ar", str(SR), "-"],
                         capture_output=True, check=True).stdout
    return np.frombuffer(out, np.float32).copy()


def _write_wav(path, x, rate=SR):
    from scipy.io import wavfile
    path.parent.mkdir(parents=True, exist_ok=True)
    wavfile.write(path, rate, (np.clip(x, -1, 1) * 32767).astype(np.int16))


def _audio_condition(cond, src, dst_stem, seed):
    rng = np.random.default_rng(seed)
    if cond == "opus_16k":
        dst = dst_stem.with_suffix(".opus"); dst.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-c:a", "libopus", "-b:a", "16k", str(dst)],
                       check=True)
        return dst
    from scipy import signal
    x = _decode(src)
    if cond == "telephone_8k":
        sos = signal.butter(6, [300, 3400], btype="bandpass", fs=SR, output="sos")
        y = signal.resample_poly(signal.sosfilt(sos, x), 1, 2); rate = SR // 2
    elif cond == "noise_10db":
        p = float(np.mean(x ** 2)) or 1e-8
        y = x + rng.normal(0, np.sqrt(p / 10 ** (10 / 10)), len(x)); rate = SR
    elif cond == "echo":
        n = int(0.3 * SR)  # 0.3 s exponentially decaying room response
        rir = rng.normal(0, 1, n) * np.exp(-np.arange(n) / (0.06 * SR)); rir[0] = 1.0
        y = signal.fftconvolve(x, rir / np.abs(rir).sum() * 4)[:len(x)]; rate = SR
    else:
        raise ValueError(cond)
    dst = dst_stem.with_suffix(".wav")
    _write_wav(dst, y / max(1.0, float(np.abs(y).max())), rate)
    return dst


def degrade(a):
    src_manifest = Path(a.manifest); root = src_manifest.parent; out = Path(a.out)
    rows = read_rows(src_manifest)
    conds = list(VIDEO) if a.kind == "video" else list(AUDIO)

    def one(job):
        cond, i, r = job
        src = root / r["path"]
        if a.kind == "video":
            dst = out / cond / r["path"]
            dst.parent.mkdir(parents=True, exist_ok=True)
            if VIDEO[cond] is None:
                if not dst.exists():
                    os.symlink(src.resolve(), dst)
            else:
                subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), *VIDEO[cond], "-an", str(dst)],
                               check=True)
            rel = r["path"]
        else:
            rel = _audio_condition(cond, src, out / cond / Path(r["path"]).with_suffix(""), seed=i).relative_to(out / cond).as_posix()
        return cond, {**r, "path": rel}

    jobs = [(c, i, r) for c in conds for i, r in enumerate(rows)]
    done = {c: [] for c in conds}
    with ThreadPoolExecutor(os.cpu_count() or 4) as ex:
        for cond, row in ex.map(one, jobs):
            done[cond].append(row)
    for cond, cond_rows in done.items():
        write_rows(out / cond / "manifest.csv", cond_rows, list(rows[0].keys()))
        print(a.kind, cond, len(cond_rows), "files", flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("itw"); p.add_argument("--root", required=True)
    p = sub.add_parser("asv21df"); p.add_argument("--keys", required=True); p.add_argument("--out", required=True)
    p.add_argument("--n", type=int, default=20000); p.add_argument("--seed", type=int, default=0)
    p.add_argument("--skip", type=int, default=0)
    p = sub.add_parser("asv21la"); p.add_argument("--keys", required=True); p.add_argument("--out", required=True)
    p.add_argument("--n", type=int, default=20000); p.add_argument("--seed", type=int, default=0)
    p = sub.add_parser("sample"); p.add_argument("--manifest", required=True); p.add_argument("--out", required=True)
    p.add_argument("--n", type=int, required=True); p.add_argument("--seed", type=int, required=True)
    p = sub.add_parser("degrade"); p.add_argument("--manifest", required=True); p.add_argument("--out", required=True)
    p.add_argument("--kind", choices=["video", "audio"], required=True)
    a = ap.parse_args()
    {"itw": itw, "asv21df": asv21df, "asv21la": asv21la, "sample": sample, "degrade": degrade}[a.cmd](a)
