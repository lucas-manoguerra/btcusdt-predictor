def test_comparison_model_factory_has_three_cpu_models_and_baseline():
    import lightgbm as lgb
    from sklearn.ensemble import HistGradientBoostingClassifier
    from sklearn.linear_model import LogisticRegression

    from app.models.compare_models import _models

    models = _models(42)
    assert set(models) == {
        "logistic_regression",
        "hist_gradient_boosting",
        "lightgbm",
        "majority_baseline",
    }
    assert isinstance(models["logistic_regression"].steps[-1][1], LogisticRegression)
    assert isinstance(models["hist_gradient_boosting"], HistGradientBoostingClassifier)
    assert isinstance(models["lightgbm"], lgb.LGBMClassifier)


def test_moving_block_bootstrap_is_reproducible_and_paired():
    import numpy as np

    from app.models.compare_models import _bootstrap_metrics

    labels = np.tile(np.array([0, 1, 2]), 40)
    perfect = np.eye(3)[labels]
    weak = np.full((len(labels), 3), 1 / 3)
    result = _bootstrap_metrics(
        [labels],
        {"perfect_model": [perfect], "majority_baseline": [weak]},
        block_length=6,
        repetitions=100,
        seed=7,
    )
    repeated = _bootstrap_metrics(
        [labels],
        {"perfect_model": [perfect], "majority_baseline": [weak]},
        block_length=6,
        repetitions=100,
        seed=7,
    )

    assert result == repeated
    assert result["status"] == "estimated"
    assert result["out_of_sample_samples"] == 120
    assert result["model_metrics"]["perfect_model"]["accuracy"]["estimate"] == 1.0
    assert result["paired_deltas_vs_majority"]["perfect_model"]["accuracy"]["delta_vs_majority"] > 0
    assert result["paired_deltas_vs_majority"]["perfect_model"]["accuracy"]["lower_95"] > 0


def test_moving_block_bootstrap_rejects_too_few_repetitions():
    import numpy as np
    import pytest

    from app.models.compare_models import _bootstrap_metrics

    with pytest.raises(ValueError, match="100"):
        _bootstrap_metrics([np.array([0, 1, 2])], {}, 1, repetitions=99)
