import json
from types import SimpleNamespace

from app.prediction.online_service import _rolling_drift


def _snapshots(recent_wrong: bool):
    rows = []
    for index in range(100):
        label = 1
        probs = [0.1, 0.8, 0.1]
        if recent_wrong and index >= 50:
            probs = [0.8, 0.1, 0.1]
        rows.append(SimpleNamespace(
            probabilities_json=json.dumps(probs),
            outcome_class=label,
        ))
    return rows


def test_drift_waits_for_minimum_chronological_blocks():
    assert _rolling_drift(_snapshots(False)[:59])["status"] == "insufficient_data"


def test_drift_requires_both_log_loss_and_brier_degradation():
    assert _rolling_drift(_snapshots(False))["status"] == "stable"
    result = _rolling_drift(_snapshots(True))
    assert result["status"] == "drift_detected"
    assert result["recent_samples"] == 50
    assert result["baseline_samples"] == 50
