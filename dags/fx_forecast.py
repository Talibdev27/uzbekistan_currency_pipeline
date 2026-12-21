"""Two ML DAGs: retrain the ARIMA model weekly, write a forecast daily."""

from __future__ import annotations

from datetime import timedelta

import pendulum
from airflow import DAG
from airflow.operators.python import PythonOperator

import forecast_job

default_args = {"owner": "ml", "retries": 2, "retry_delay": timedelta(minutes=5)}
START = pendulum.datetime(2026, 12, 1, tz="Asia/Tashkent")

with DAG(
    dag_id="fx_retrain_weekly",
    description="Refit ARIMA(2,1,2) on all daily rates, save its numbers in ml.arima_models",
    start_date=START,
    schedule="0 15 * * 1",          # Mondays 15:00, before that day's forecast
    catchup=False,
    default_args=default_args,
    tags=["ml", "fx"],
):
    PythonOperator(task_id="retrain_usd", python_callable=forecast_job.retrain,
                   op_kwargs={"currency": "USD"}, execution_timeout=timedelta(minutes=10))

with DAG(
    dag_id="fx_predict_daily",
    description="Forecast the next USD rate with a 95% range into ml.fx_forecasts",
    start_date=START,
    schedule="30 16 * * *",         # 30 min after cbu_currency_pipeline (16:00) loads new rates
    catchup=False,
    default_args=default_args,
    tags=["ml", "fx"],
):
    PythonOperator(task_id="predict_usd", python_callable=forecast_job.predict,
                   op_kwargs={"currency": "USD"}, execution_timeout=timedelta(minutes=5))
