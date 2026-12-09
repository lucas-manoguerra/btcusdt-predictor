import numpy as np
import pandas as pd

from app.models.evaluate_walk_forward import _metrics
from app.models.label_sensitivity import class_shares


def test_class_shares_reports_all_three_classes():
    shares = class_shares(pd.Series([-1, -1, 0, 1]))
    assert shares == {"bearish": 0.5, "neutral": 0.25, "bullish": 0.25}


def test_walk_forward_metrics_include_all_classes():
    y_true = pd.Series([0, 1, 2])
    probabilities = np.eye(3)
    result = _metrics(y_true, probabilities)

    assert result["accuracy"] == 1.0
    assert result["balanced_accuracy"] == 1.0
    assert result["macro_f1"] == 1.0
    assert result["class_distribution"] == {
        "-1": 1,
        "0": 1,
        "1": 1,
    }
