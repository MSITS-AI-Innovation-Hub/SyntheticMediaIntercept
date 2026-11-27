import json

import pytest

from deeptrace.benchmark.runner import dataset_fingerprint, load_manifest, main, run_benchmark
from deeptrace.detectors import DummyDetector
from deeptrace.hashing import sha256_file


@pytest.fixture
def dataset(tmp_path):
    rows = ["path,label,source"]
    for i in range(20):
        name = f"clip_{i}.bin"
        (tmp_path / name).write_bytes(f"content {i}".encode())
        rows.append(f"{name},{'synthetic' if i % 2 else 'authentic'},unit")
    m = tmp_path / "manifest.csv"
    m.write_text("\n".join(rows) + "\n")
    return m


def test_run_record_has_provenance(dataset):
    rec = run_benchmark(DummyDetector(), dataset, n_boot=100)
    assert rec["detector"] == {"name": "dummy", "version": "0.1.0", "modality": "video"}
    assert rec["dataset"]["n_items"] == 20
    assert len(rec["dataset"]["fingerprint_sha256"]) == 64
    assert rec["metrics"]["n"] == 20
    assert rec["items"][0]["source"] == "unit"
    json.dumps(rec, allow_nan=False)  # Raises on NaN, which is not valid JSON.


def test_fingerprint_order_independent_but_content_sensitive(dataset):
    root = dataset.parent
    rows = load_manifest(dataset)
    fp1, _ = dataset_fingerprint(rows, root)
    fp2, _ = dataset_fingerprint(list(reversed(rows)), root)
    assert fp1 == fp2
    (root / rows[0]["path"]).write_bytes(b"tampered")
    fp3, _ = dataset_fingerprint(rows, root)
    assert fp3 != fp1


def test_metrics_reproducible_across_runs(dataset):
    a = run_benchmark(DummyDetector(), dataset, n_boot=100, seed=3)
    b = run_benchmark(DummyDetector(), dataset, n_boot=100, seed=3)
    assert a["metrics"] == b["metrics"]
    assert a["run_id"] != b["run_id"]


class FlakyDetector(DummyDetector):
    def __init__(self, fail_on):
        super().__init__()
        self.fail_on = set(fail_on)

    def detect(self, media_path):
        if media_path.name in self.fail_on:
            raise RuntimeError("cannot decode")
        return super().detect(media_path)


def test_failures_recorded_not_dropped(dataset):
    rec = run_benchmark(FlakyDetector({"clip_3.bin", "clip_4.bin"}), dataset, n_boot=100)
    assert rec["dataset"]["n_items"] == 20
    assert rec["dataset"]["n_scored"] == 18
    assert rec["dataset"]["n_failed"] == 2
    assert rec["metrics"]["n"] == 18
    assert sorted(f["path"] for f in rec["failures"]) == ["clip_3.bin", "clip_4.bin"]
    assert rec["failures"][0]["error"] == "RuntimeError: cannot decode"
    assert len(rec["failures"][0]["sha256"]) == 64
    json.dumps(rec, allow_nan=False)


def test_all_items_failing_is_an_error(dataset):
    names = [f"clip_{i}.bin" for i in range(20)]
    with pytest.raises(RuntimeError, match="failed on all 20"):
        run_benchmark(FlakyDetector(names), dataset, n_boot=100)


def test_bad_label_rejected(tmp_path):
    m = tmp_path / "m.csv"
    m.write_text("path,label\nx.bin,maybe\n")
    with pytest.raises(ValueError, match="bad label"):
        load_manifest(m)


def test_manifest_with_bom_loads(tmp_path):
    # Excel's "CSV UTF-8" export starts the file with a byte-order mark.
    m = tmp_path / "m.csv"
    m.write_bytes("path,label\nx.bin,fake\n".encode("utf-8-sig"))
    assert load_manifest(m) == [{"path": "x.bin", "label": 1}]


def test_manifest_columns_cannot_overwrite_detector_output(tmp_path):
    (tmp_path / "a.bin").write_bytes(b"a")
    (tmp_path / "b.bin").write_bytes(b"b")
    m = tmp_path / "m.csv"
    m.write_text("path,label,score,sha256\na.bin,real,0.99,bogus\nb.bin,fake,0.01,bogus\n")
    rec = run_benchmark(DummyDetector(), m, n_boot=10)
    for it in rec["items"]:
        assert it["score"] == DummyDetector().detect(tmp_path / it["path"]).score
        assert it["sha256"] == sha256_file(tmp_path / it["path"])


def test_cli_writes_run_file(dataset, tmp_path, capsys):
    out = tmp_path / "runs"
    assert main(["--manifest", str(dataset), "--out", str(out), "--n-boot", "50"]) == 0
    files = list(out.glob("*.json"))
    assert len(files) == 1
    assert "accuracy" in capsys.readouterr().out


def test_commit_falls_back_to_the_job_commit_file(tmp_path, monkeypatch):
    from deeptrace.benchmark import runner
    monkeypatch.setattr(runner, "_repo_commit", lambda: None)
    monkeypatch.setattr(runner, "JOB_COMMIT", tmp_path / "JOB_COMMIT")
    assert runner._git_commit() is None
    (tmp_path / "JOB_COMMIT").write_text("f432a09\n")
    assert runner._git_commit() == "f432a09"
