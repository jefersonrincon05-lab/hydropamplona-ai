"""Banco de evaluación reproducible sobre tormentas sintéticas independientes.

La lámina de referencia procede del método SCS-CN y no de aforos ni eventos
observados. Se estiman métricas para la aproximación de esa fórmula en datos
sintéticos retenidos. El experimento no mide capacidad predictiva local.
"""

import numpy as np
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import LinearRegression
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import train_test_split

from .science import runoff

FEATURES = (
    "precipitation_mm",
    "slope_deg",
    "elevation_m",
    "vegetation_pct",
    "curve_number",
    "impervious_pct",
    "antecedent_moisture_index",
)


def evaluate_synthetic(samples: int = 600, seed: int = 42, include_xgboost: bool = True) -> dict:
    """Entrena modelos para aproximar SCS-CN y los evalúa en un conjunto retenido."""
    if not 100 <= samples <= 5_000:
        raise ValueError("Usa entre 100 y 5 000 escenarios sintéticos.")
    if not 0 <= seed < 2 ** 32:
        raise ValueError("La semilla debe ser un entero entre 0 y 4 294 967 295.")
    rng = np.random.default_rng(seed)
    precipitation = rng.uniform(2, 200, samples)
    slope = rng.uniform(0.5, 42, samples)
    elevation = rng.uniform(1_300, 4_200, samples)
    impervious = rng.uniform(0, 0.85, samples)
    vegetation = rng.uniform(0, 1, samples) * (1 - impervious)
    moisture = rng.integers(0, 3, samples)
    # El CN pervious proviene de un generador sintético, sin relación con un
    # inventario local de suelos. El CN compuesto se pondera por superficie.
    pervious_cn = rng.uniform(53, 82, samples) - 15 * vegetation
    curve_number = pervious_cn * (1 - impervious) + 98 * impervious
    predictors = np.column_stack((
        precipitation, slope, elevation, vegetation * 100, curve_number, impervious * 100, moisture,
    ))
    moisture_labels = ("dry", "normal", "wet")
    target = np.array([
        runoff(float(rain), float(rain), 1.0, 0.5, float(cn), moisture=moisture_labels[level])["scs_cn"]["runoff_mm"]
        for rain, cn, level in zip(precipitation, curve_number, moisture)
    ])
    x_train, x_test, y_train, y_test = train_test_split(predictors, target, test_size=0.25, random_state=seed)
    regressors = {
        "linear_regression": LinearRegression(),
        "random_forest": RandomForestRegressor(n_estimators=150, min_samples_leaf=2, random_state=seed, n_jobs=1),
    }
    xgboost_available = False
    if include_xgboost:
        try:
            from xgboost import XGBRegressor
        except ImportError:
            pass
        else:
            regressors["xgboost"] = XGBRegressor(
                n_estimators=120, max_depth=4, learning_rate=0.08, random_state=seed, n_jobs=1,
            )
            xgboost_available = True

    metrics = {}
    for name, regressor in regressors.items():
        regressor.fit(x_train, y_train)
        predictions = regressor.predict(x_test)
        metrics[name] = {
            "mae_mm": float(mean_absolute_error(y_test, predictions)),
            "rmse_mm": float(np.sqrt(mean_squared_error(y_test, predictions))),
            "r2": float(r2_score(y_test, predictions)),
        }
    return {
        "data_source": "synthetic_scs_cn",
        "field_validated": False,
        "samples": samples,
        "train_samples": len(y_train),
        "test_samples": len(y_test),
        "seed": seed,
        "features": list(FEATURES),
        "target": "runoff_mm",
        "xgboost_available": xgboost_available,
        "metrics": metrics,
        "note": (
            "Evaluación sobre escenarios generados con SCS-CN. La pendiente y la elevación son covariables "
            "sintéticas sin efecto en la lámina de referencia. El CN compuesto incorpora la impermeabilización "
            "y cobertura vegetal. Las métricas no representan validación de campo."
        ),
    }
