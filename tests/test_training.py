import numpy as np
import pandas as pd
import pytest

from app.models.train_baseline import chronological_purged_split, multiclass_brier_score


def test_chronological_split_purges_horizon():
    frame = pd.DataFrame({"value": np.arange(1000)})
    train, validation, test = chronological_purged_split(frame, horizon_bars=24)
    assert train.index.max() < validation.index.min()
    assert validation.index.min() - train.index.max() == 25
    assert test.index.min() - validation.index.max() == 25


def test_split_rejects_insufficient_rows():
    with pytest.raises(ValueError, match="Insufficient labeled rows"):
        chronological_purged_split(pd.DataFrame({"x": range(100)}), horizon_bars=48)


def test_multiclass_brier_score_perfect_predictions():
    y_true = np.array([0, 1, 2])
    probabilities = np.eye(3)
    assert multiclass_brier_score(y_true, probabilities) == 0.0
