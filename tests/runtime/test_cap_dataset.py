"""LOCAL-P0-CAP dataset/validator units (small-scale, keyless).

S0-only generation keeps the test fast; S1..S3 shapes are exercised by
the evidence run itself. The fail-closed validator self-test runs
in-process.
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "poc/phase0/CAP"))

import dataset as cap_dataset  # noqa: E402
import evidence_runner as cap_validator  # noqa: E402


def test_dataset_s0_generates_and_validates(tmp_path):
    root = cap_dataset.generate_scale(tmp_path, "S0", cap_dataset.SEED)
    result = cap_dataset.validate_scale(root, "S0")
    assert result["ok"] is True
    assert result["decisions"] == 1 and result["events"] == 10
    assert result["healthy_logs"] == 1
    assert result["duplicate_or_gap_free"] is True


def test_dataset_is_deterministic_for_seed(tmp_path):
    a = cap_dataset.generate_scale(tmp_path / "a", "S0", cap_dataset.SEED)
    b = cap_dataset.generate_scale(tmp_path / "b", "S0", cap_dataset.SEED)
    ha = cap_dataset.validate_scale(a, "S0")["log_hashes"]
    hb = cap_dataset.validate_scale(b, "S0")["log_hashes"]
    assert ha == hb


def test_validator_self_test():
    assert cap_validator.self_test() == 0


def test_validator_rejects_wrong_event_count(tmp_path):
    cap = cap_validator._base_capacity()
    cap["CAP-01"]["dataset_validation"]["S2"]["events"] = 49999
    derived, errors = cap_validator.derive(cap)
    assert derived["CAP-01"] == "FAIL"
    assert any("!= §4 50000" in e for e in errors)
