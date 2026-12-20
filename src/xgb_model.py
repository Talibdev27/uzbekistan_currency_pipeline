"""XGBoost forecast of the next published USD rate, from the dbt feature table.

Trees cannot predict values they never saw (the rate keeps rising above the
training range), so the model predicts the CHANGE from the last published rate:
    forecast = last published rate + predicted change
Same data, time split, metrics and MLflow experiment as src/baseline.py.

Run from the host machine:
    WAREHOUSE_HOST=localhost WAREHOUSE_PORT=5434 python3 src/xgb_model.py
"""

import mlflow
import pandas as pd
import psycopg2
from xgboost import XGBRegressor

from baseline import DAILY_ERA_START, EXPERIMENT, TEST_START, metrics
from cbu_extract import warehouse_dsn

CURRENCY = "USD"
PARAMS = {"n_estimators": 300, "max_depth": 3, "learning_rate": 0.03, "random_state": 0}


def load_features(currency):
    """Published days of fct_fx_features, oldest first."""
    query = """
        select * from marts.fct_fx_features
        where currency_code = %s and is_published and calendar_date >= %s
        order by calendar_date
    """
    with psycopg2.connect(warehouse_dsn()) as conn:
        with conn.cursor() as cur:
            cur.execute(query, (currency, DAILY_ERA_START))
            df = pd.DataFrame(cur.fetchall(), columns=[c.name for c in cur.description])
    df = df.set_index(pd.to_datetime(df.pop("calendar_date")))   # dates become the row labels
    return df.drop(columns="currency_code").astype(float)        # numbers (and true/false) as floats


def build_xy(df):
    """Features from the PREVIOUS published day only (shift(1)), target = today's change."""
    prev = df.shift(1)                                   # what we knew before today
    X = pd.DataFrame({
        "pct_change_1d": prev["pct_change_1d"],
        "pct_change_7d": prev["pct_change_7d"],
        "std_7d_pct": 100 * prev["rolling_std_7d"] / prev["uzs_per_unit"],
        "std_30d_pct": 100 * prev["rolling_std_30d"] / prev["uzs_per_unit"],
        "gap_to_mean_7d_pct": 100 * (prev["uzs_per_unit"] / prev["rolling_mean_7d"] - 1),
        "gap_to_mean_30d_pct": 100 * (prev["uzs_per_unit"] / prev["rolling_mean_30d"] - 1),
        "day_of_week": df["day_of_week"],                # known in advance for the day we predict
        "month": df["month"],
    })
    y = df["uzs_per_unit"] - prev["uzs_per_unit"]        # change since the last published rate
    keep = X.notna().all(axis=1) & y.notna()
    return X[keep], y[keep], prev["uzs_per_unit"][keep]


if __name__ == "__main__":
    mlflow.set_experiment(EXPERIMENT)
    X, y, last_rate = build_xy(load_features(CURRENCY))
    is_train = X.index < TEST_START                      # time split: never shuffle
    model = XGBRegressor(**PARAMS).fit(X[is_train], y[is_train])

    actual = (last_rate + y)[~is_train]
    forecast = last_rate[~is_train] + model.predict(X[~is_train])
    scores = metrics(actual, forecast)
    naive = metrics(actual, last_rate[~is_train])
    print(f"train {is_train.sum()} days, test {(~is_train).sum()} days")
    print(pd.DataFrame({"XGBoost": scores, "naive (= last rate)": naive}).T.round(3))
    print("\nfeature importance:")
    print(pd.Series(model.feature_importances_, index=X.columns).sort_values(ascending=False).round(3))

    with mlflow.start_run(run_name=f"{CURRENCY} | XGBoost"):
        mlflow.log_params({"currency": CURRENCY, "model": "XGBoost", "family": "tree",
                           "test_start": TEST_START, **PARAMS})
        mlflow.log_metrics({"mae": scores["MAE"], "rmse": scores["RMSE"], "mape_pct": scores["MAPE_%"]})
