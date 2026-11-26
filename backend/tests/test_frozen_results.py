"""The validation results frozen on 2026-11-26 must not change.

validation_summary.json may gain new, dated entries after the freeze; the
figures below may not be edited. To report a later result, add it as a new
entry; never change these.
"""
import json
from pathlib import Path

SUMMARY = Path(__file__).resolve().parents[2] / "docs" / "benchmarks" / "validation_summary.json"
FROZEN = json.loads(r"""{
 "audio_test_sets_fixed_0_5": {
  "ASVspoof 2019 LA eval, as MP3 64k/128k (n=71,237)": {
   "accuracy": 0.9973,
   "accuracy_ci95": [
    0.9969,
    0.9977
   ],
   "fpr": 0.0033,
   "fpr_ci95": [
    0.0022,
    0.0049
   ]
  },
  "ASVspoof 2019 LA eval, clean, attacks unseen in training (n=71,237)": {
   "accuracy": 0.9952,
   "accuracy_ci95": [
    0.9946,
    0.9956
   ],
   "fpr": 0.0027,
   "fpr_ci95": [
    0.0018,
    0.0042
   ]
  },
  "Codec check: LibriSpeech vs macOS TTS as WAV (n=42)": {
   "accuracy": 0.976,
   "accuracy_ci95": [
    0.877,
    0.996
   ],
   "fpr": 0.033,
   "fpr_ci95": [
    0.006,
    0.167
   ]
  },
  "Codec check: as AAC 128k (n=42)": {
   "accuracy": 0.929,
   "accuracy_ci95": [
    0.81,
    0.975
   ],
   "fpr": 0.1,
   "fpr_ci95": [
    0.035,
    0.256
   ]
  },
  "Codec check: as MP3 128k or 64k (n=42 each)": {
   "accuracy": 0.905,
   "accuracy_ci95": [
    0.779,
    0.962
   ],
   "fpr": 0.133,
   "fpr_ci95": [
    0.053,
    0.297
   ]
  }
 },
 "in_distribution_test_sets_fixed_0_5": {
  "DFD actor split (n=104)": {
   "accuracy": 0.962,
   "accuracy_ci95": [
    0.905,
    0.985
   ],
   "fpr": 0.019,
   "fpr_ci95": [
    0.003,
    0.101
   ]
  },
  "FF++ c23 (n=104)": {
   "accuracy": 0.933,
   "accuracy_ci95": [
    0.868,
    0.967
   ],
   "fpr": 0.038,
   "fpr_ci95": [
    0.011,
    0.13
   ]
  },
  "RTFS-10k test (n=200)": {
   "accuracy": 0.935,
   "accuracy_ci95": [
    0.892,
    0.962
   ],
   "fpr": 0.09,
   "fpr_ci95": [
    0.048,
    0.162
   ]
  }
 },
 "independent_test_sets_fixed_0_5": {
  "Celeb-DF v2 official test (n=518: 178 real, 340 fake; never used for training, selection or calibration)": {
   "accuracy": 0.73,
   "accuracy_ci95": [
    0.69,
    0.766
   ],
   "auc": 0.822,
   "fpr": 0.702,
   "fpr_ci95": [
    0.631,
    0.765
   ]
  }
 },
 "targets": {
  "accuracy": ">= 0.85",
  "false_positive_rate": "< 0.10"
 },
 "unseen_source_leave_one_out_fixed_0_5": {
  "DFD held out (n=500)": {
   "accuracy": 0.844,
   "accuracy_ci95": [
    0.81,
    0.873
   ],
   "auc": 0.929,
   "fpr": 0.052,
   "fpr_ci95": [
    0.031,
    0.087
   ]
  },
  "FF++ held out (n=1,400)": {
   "accuracy": 0.653,
   "accuracy_ci95": [
    0.628,
    0.677
   ],
   "auc": 0.78,
   "fpr": 0.044,
   "fpr_ci95": [
    0.031,
    0.062
   ]
  },
  "RTFS-10k held out (n=2,400)": {
   "accuracy": 0.823,
   "accuracy_ci95": [
    0.807,
    0.838
   ],
   "auc": 0.91,
   "fpr": 0.123,
   "fpr_ci95": [
    0.106,
    0.143
   ]
  },
  "SDFVD, deployed model (development data, n=106)": {
   "accuracy": 0.906,
   "accuracy_ci95": [
    0.835,
    0.948
   ],
   "auc": 0.966,
   "fpr": 0.075,
   "fpr_ci95": [
    0.03,
    0.179
   ]
  }
 }
}""")


def test_frozen_results_are_unchanged():
    summary = json.loads(SUMMARY.read_text())
    assert summary["status"] == "frozen_2026-11-26"
    for key, sets in FROZEN.items():
        if key == "targets":
            assert summary[key] == sets
            continue
        for name, figures in sets.items():
            assert summary[key][name] == figures, f"frozen result changed: {key} / {name}"
