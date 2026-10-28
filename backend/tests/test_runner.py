import json

import pytest

from deeptrace.benchmark.runner import dataset_fingerprint, load_manifest, main, run_benchmark
from deeptrace.detectors import DummyDetector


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


def test_bad_label_rejected(tmp_path):
    m = tmp_path / "m.csv"
    m.write_text("path,label\nx.bin,maybe\n")
    with pytest.raises(ValueError, match="bad label"):
        load_manifest(m)


def test_cli_writes_run_file(dataset, tmp_path, capsys):
    out = tmp_path / "runs"
    assert main(["--manifest", str(dataset), "--out", str(out), "--n-boot", "50"]) == 0
    files = list(out.glob("*.json"))
    assert len(files) == 1
    assert "accuracy" in capsys.readouterr().out
