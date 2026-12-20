"""ARIMA forecasts of the next published USD rate, compared with the naive baseline.

Same data, same time split and same metrics as src/baseline.py, logged to the
same MLflow experiment, so the results sit next to each other.

Run from the host machine:
    WAREHOUSE_HOST=localhost WAREHOUSE_PORT=5433 python3 src/arima_model.py
"""

import warnings

import mlflow
import pandas as pd
from statsmodels.tsa.arima.model import ARIMA

from baseline import EXPERIMENT, TEST_START, load_rates, metrics

CURRENCY = "USD"
ORDERS = [(1, 1, 0), (0, 1, 1), (1, 1, 1), (2, 1, 2)]   # (p, d, q) candidates to try


def one_step_forecasts(rates, order):
    """Fit on the train part only, then predict each test day from the days before it."""
    train = rates[rates.index < TEST_START]
    fitted = ARIMA(train.values, order=order).fit()            # learns its numbers from train only
    full = fitted.apply(rates.values)                          # same numbers, run over train + test
    preds = full.predict(start=len(train), end=len(rates) - 1) # each one uses only earlier days
    return fitted.aic, pd.Series(preds, index=rates.index[len(train):])


if __name__ == "__main__":
    warnings.filterwarnings("ignore")                          # statsmodels prints many fit warnings
    mlflow.set_experiment(EXPERIMENT)
    rates = load_rates(CURRENCY)
    test = rates[rates.index >= TEST_START]

    rows = {}
    for order in ORDERS:
        aic, preds = one_step_forecasts(rates, order)
        scores = metrics(test, preds)
        rows[f"ARIMA{order}"] = {"AIC": aic, **scores}
        with mlflow.start_run(run_name=f"{CURRENCY} | ARIMA{order}"):
            mlflow.log_params({"currency": CURRENCY, "model": f"ARIMA{order}",
                               "family": "arima", "test_start": TEST_START})
            mlflow.log_metrics({"mae": scores["MAE"], "rmse": scores["RMSE"],
                                "mape_pct": scores["MAPE_%"], "aic": aic})

    rows["naive (= last rate)"] = {"AIC": float("nan"), **metrics(test, rates.shift(1)[test.index])}
    print(pd.DataFrame(rows).T.sort_values("MAE").round(3))
