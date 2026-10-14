from __future__ import annotations

from datetime import timedelta
from pathlib import Path

import pendulum
from airflow import DAG
from airflow.operators.bash import BashOperator
from airflow.operators.python import PythonOperator

import cbu_extract

DBT_PROJECT_DIR = Path("/opt/airflow/dbt/cbu_fx")
DBT_PROFILES_DIR = Path("/opt/airflow/dbt")


def extract_and_load(**context) -> dict:
    logical_date = context["data_interval_end"].date()
    result = cbu_extract.run(logical_date)
    context["ti"].xcom_push(key="load_result", value=result)
    return result


default_args = {
    "owner": "data-engineering",
    "retries": 3,
    "retry_delay": timedelta(minutes=5),
    "retry_exponential_backoff": True,
    "email_on_failure": False,
}

with DAG(
    dag_id="cbu_currency_pipeline",
    description="Daily CBU FX extract -> Postgres -> dbt",
    start_date=pendulum.datetime(2026, 10, 1, tz="Asia/Tashkent"),
    schedule="0 16 * * *",
    catchup=False,
    max_active_runs=1,
    default_args=default_args,
    tags=["cbu", "fx", "uzbekistan", "dwh"],
    doc_md="""
    Bank-style daily FX pipeline.

    * Extract: Central Bank of Uzbekistan public JSON API
    * Load: idempotent upsert into `raw.cbu_fx_rates` (PK: rate_date + currency_code)
    * Transform: dbt staging + marts
    * Quality: dbt tests (not null, unique, positive rates)

    Schedule is 16:00 Asia/Tashkent-ish UTC offset: CBU usually publishes
    the next day's official rates in the afternoon. `catchup=False` keeps
    local first-run quiet; set it to True for historical backfill.
    """,
) as dag:
    extract_load = PythonOperator(
        task_id="extract_and_load",
        python_callable=extract_and_load,
        execution_timeout=timedelta(minutes=5),
    )

    dbt_run = BashOperator(
        task_id="dbt_run",
        bash_command=(
            "dbt run --project-dir {{ params.project_dir }} "
            "--profiles-dir {{ params.profiles_dir }}"
        ),
        params={
            "project_dir": str(DBT_PROJECT_DIR),
            "profiles_dir": str(DBT_PROFILES_DIR),
        },
        execution_timeout=timedelta(minutes=10),
    )

    dbt_test = BashOperator(
        task_id="dbt_test",
        bash_command=(
            "dbt test --project-dir {{ params.project_dir }} "
            "--profiles-dir {{ params.profiles_dir }}"
        ),
        params={
            "project_dir": str(DBT_PROJECT_DIR),
            "profiles_dir": str(DBT_PROFILES_DIR),
        },
        execution_timeout=timedelta(minutes=10),
    )

    extract_load >> dbt_run >> dbt_test
