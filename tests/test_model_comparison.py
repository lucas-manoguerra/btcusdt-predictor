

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
