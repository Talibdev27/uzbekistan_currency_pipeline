"""Baseline forecasts for the next published CBU rate, with a time-based split.

Every real model must beat these simple rules, or it is not worth using.

Run from the host machine:
    WAREHOUSE_HOST=localhost WAREHOUSE_PORT=5433 python3 src/baseline.py
"""

import mlflow
import numpy as np
import pandas as pd
import psycopg2

from cbu_extract import warehouse_dsn

DAILY_ERA_START = "2021-02-17"   # before this the CBU published weekly (see EDA notebook 1)
TEST_START = "2026-01-01"        # train on everything before, test on everything from here
EXPERIMENT = "fx-forecast"       # one MLflow experiment for ALL models, so they are easy to compare


def load_rates(currency):
    """Published rates only (no forward-filled copies), daily era, oldest first."""
    query = """
        select calendar_date, uzs_per_unit
        from marts.fct_fx_features
        where currency_code = %s and is_published and calendar_date >= %s
        order by calendar_date
    """
    with psycopg2.connect(warehouse_dsn()) as conn:
        with conn.cursor() as cur:
            cur.execute(query, (currency, DAILY_ERA_START))
            rows = cur.fetchall()
    return pd.Series([float(r[1]) for r in rows], index=pd.to_datetime([r[0] for r in rows]))


def metrics(actual, predicted):
    """MAE and RMSE in UZS, MAPE in %."""
    error = actual - predicted
    return {
        "MAE": np.mean(np.abs(error)),
        "RMSE": np.sqrt(np.mean(error ** 2)),
        "MAPE_%": 100 * np.mean(np.abs(error / actual)),
    }


def evaluate(currency):
    rates = load_rates(currency)
    test = rates[rates.index >= TEST_START]          # time split: never shuffle
    print(f"{currency}: train {len(rates) - len(test)} days "
          f"(to {rates[rates.index < TEST_START].index.max().date()}), "
          f"test {len(test)} days (from {test.index.min().date()})")

    forecasts = {
        "naive (= last rate)": rates.shift(1),                    # tomorrow = today
        "mean of last 7": rates.rolling(7).mean().shift(1),       # average of the 7 rates before
        "drift (last + last change)": rates.shift(1) + rates.diff().shift(1),  # assume the trend goes on
    }
    # shift(1) means each forecast only uses rates published BEFORE the day it predicts
    return pd.DataFrame({name: metrics(test, f[test.index]) for name, f in forecasts.items()}).T


def log_to_mlflow(currency, results):
    """One MLflow run per (currency, model): what we tried (params) and how good it was (metrics)."""
    for model_name, row in results.iterrows():
        with mlflow.start_run(run_name=f"{currency} | {model_name}"):
            mlflow.log_params({"currency": currency, "model": model_name,
                               "family": "baseline", "test_start": TEST_START})
            mlflow.log_metrics({"mae": row["MAE"], "rmse": row["RMSE"], "mape_pct": row["MAPE_%"]})


if __name__ == "__main__":
    mlflow.set_experiment(EXPERIMENT)       # created on first use; runs are saved in ./mlruns
    for ccy in ["USD", "EUR", "RUB"]:
        results = evaluate(ccy)
        print(results.round(3), "\n")
        log_to_mlflow(ccy, results)
