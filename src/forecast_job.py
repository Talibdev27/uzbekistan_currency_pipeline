"""Production forecast job, run by Airflow (dags/fx_forecast.py).

retrain(): weekly. Fit ARIMA(2,1,2) on all daily-era rates, save its numbers in ml.arima_models.
predict(): daily. Load the newest saved numbers, forecast the next published rate with a 95% range,
           upsert it into ml.fx_forecasts.
Kept free of mlflow/xgboost so it only needs statsmodels inside the Airflow image.

Run by hand from the host machine:
    WAREHOUSE_HOST=localhost WAREHOUSE_PORT=5434 python3 src/forecast_job.py
"""

from collections import Counter
from datetime import timedelta

import psycopg2
from statsmodels.tsa.arima.model import ARIMA

from cbu_extract import warehouse_dsn

ORDER = (2, 1, 2)                  # lowest AIC in src/arima_model.py
DAILY_ERA_START = "2021-02-17"     # same as src/baseline.py
TABLES = """
create schema if not exists ml;
create table if not exists ml.arima_models (
    currency_code text not null, trained_at timestamptz not null default now(),
    trained_until date not null, p int, d int, q int, params double precision[] not null, aic double precision,
    primary key (currency_code, trained_at));
create table if not exists ml.fx_forecasts (
    currency_code text not null, forecast_for date not null, forecast double precision not null,
    low_95 double precision not null, high_95 double precision not null,
    model_trained_at timestamptz not null, made_at timestamptz not null default now(),
    primary key (currency_code, forecast_for));
"""


def load_rates(cur, currency):
    cur.execute("""select calendar_date, uzs_per_unit from marts.fct_fx_features
                   where currency_code = %s and is_published and calendar_date >= %s
                   order by calendar_date""", (currency, DAILY_ERA_START))
    rows = cur.fetchall()
    return [r[0] for r in rows], [float(r[1]) for r in rows]


def retrain(currency="USD"):
    with psycopg2.connect(warehouse_dsn()) as conn, conn.cursor() as cur:
        cur.execute(TABLES)
        dates, values = load_rates(cur, currency)
        fitted = ARIMA(values, order=ORDER).fit()               # the slow part: learn the numbers
        cur.execute("""insert into ml.arima_models (currency_code, trained_until, p, d, q, params, aic)
                       values (%s, %s, %s, %s, %s, %s, %s)""",
                    (currency, dates[-1], *ORDER, fitted.params.tolist(), float(fitted.aic)))
    print(f"retrained {currency} ARIMA{ORDER} on {len(values)} days up to {dates[-1]}")


def next_publish_dates(dates, n):
    """Estimate the next n publishing dates from the weekdays the bank used in its last 30 rates."""
    counts = Counter(d.weekday() for d in dates[-30:])
    usual = {day for day, seen in counts.items() if seen >= 3}   # ignore one-off weekend rates
    found, day = [], dates[-1]
    while len(found) < n:
        day += timedelta(days=1)
        if day.weekday() in usual:
            found.append(day)
    return found


def make_forecast(cur, currency, steps):
    """Forecast the next `steps` published rates with the newest saved model. Only reads from Postgres."""
    cur.execute("""select trained_at, p, d, q, params from ml.arima_models
                   where currency_code = %s order by trained_at desc limit 1""", (currency,))
    saved = cur.fetchone()                                       # newest saved model
    if saved is None:
        raise LookupError(f"no trained model for {currency}")
    trained_at, p, d, q, params = saved
    dates, values = load_rates(cur, currency)
    model = ARIMA(values, order=(p, d, q)).filter(params)       # fast: reuse the numbers, no refit
    fc = model.get_forecast(steps)
    points = [{"date": day, "forecast": float(mean), "low_95": float(low), "high_95": float(high)}
              for day, mean, (low, high) in zip(next_publish_dates(dates, steps), fc.predicted_mean,
                                                fc.conf_int(alpha=0.05))]
    return {"last_rate_date": dates[-1], "last_rate": values[-1], "model_trained_at": trained_at, "points": points}


def predict(currency="USD"):
    with psycopg2.connect(warehouse_dsn()) as conn, conn.cursor() as cur:
        cur.execute(TABLES)
        result = make_forecast(cur, currency, steps=1)           # one step ahead
        pt = result["points"][0]
        cur.execute("""insert into ml.fx_forecasts
                       (currency_code, forecast_for, forecast, low_95, high_95, model_trained_at)
                       values (%s, %s, %s, %s, %s, %s)
                       on conflict (currency_code, forecast_for) do update set
                       forecast = excluded.forecast, low_95 = excluded.low_95, high_95 = excluded.high_95,
                       model_trained_at = excluded.model_trained_at, made_at = now()""",
                    (currency, pt["date"], pt["forecast"], pt["low_95"], pt["high_95"], result["model_trained_at"]))
    print(f"{currency} {pt['date']}: {pt['forecast']:.1f} (95%: {pt['low_95']:.1f} to {pt['high_95']:.1f})")


if __name__ == "__main__":
    retrain()
    predict()
