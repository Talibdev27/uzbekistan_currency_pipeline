# Uzbekistan Currency Pipeline

Daily FX pipeline with a forecast on top: **CBU public API → PostgreSQL → dbt → ARIMA → FastAPI + Streamlit**, scheduled by Airflow, all in Docker.

This is a small version of a bank DWH flow: data arrives, is stored reliably, is cleaned, is tested, and runs on a schedule. A model then forecasts the next USD rates.

## Architecture

```mermaid
flowchart LR
    cbu["CBU API"] --> load["Load + dbt<br/>daily 16:00"]
    load --> marts[("raw, staging,<br/>marts")]
    marts --> retrain["Retrain ARIMA<br/>Monday 15:00"]
    retrain --> models[("ml.arima_models")]
    marts --> predict["Predict<br/>daily 16:30"]
    models --> predict
    predict --> forecasts[("ml.fx_forecasts")]
    marts --> api["FastAPI<br/>/forecast"]
    models --> api
    api --> dash["Streamlit<br/>dashboard"]
    marts -->|history| dash

    classDef job fill:#ffe0b2,stroke:#e65100,color:#000
    classDef store fill:#bbdefb,stroke:#0d47a1,color:#000
    class load,retrain,predict job
    class marts,models,forecasts store
```

Orange = Airflow jobs (Tashkent time). Blue = PostgreSQL schemas and tables. The API calculates its forecast on request from the newest saved model; `ml.fx_forecasts` keeps a daily record of past forecasts.

## Model results

Task: forecast the **next published USD rate**. Models were trained on 2021-02-17 to 2025-12-30 and tested on the 243 rates published from 2026-01-05 to 2026-12-23. The split is by time, never shuffled, and every forecast uses only rates published before the day it predicts.

| Model | MAE (UZS) | RMSE (UZS) | MAPE | MAE vs naive |
| --- | --- | --- | --- | --- |
| **ARIMA(2,1,2)** | **25.8** | **31.3** | **0.214%** | **-12.9%** |
| XGBoost on dbt lag features | 26.7 | 33.4 | 0.222% | -9.8% |
| Naive (next rate = last rate) | 29.6 | 35.5 | 0.246% | baseline |
| Drift (last rate + last change) | 30.5 | 40.3 | 0.253% | +2.9% |
| Mean of the last 7 rates | 46.2 | 58.1 | 0.384% | +56.1% |

- ARIMA(2,1,2) was chosen by the lowest AIC on the training data, not by its test score. It is the model that Airflow retrains and the API serves.
- The gain is real but small: about 4 UZS on a rate near 12,000. This is one test year, and a calm one.
- The 95% range is too narrow: 22 of 243 real rates (9.1%) fell outside it, where about 5% is expected.
- These scores are for one step ahead only. Longer forecasts from the API have not been scored.

Reproduce (the test period grows as new rates arrive, so the numbers move slightly). Set `WAREHOUSE_PORT` to the port in your `.env`:

```bash
pip install -r requirements-ml.txt
export WAREHOUSE_HOST=localhost WAREHOUSE_PORT=5433
python3 src/baseline.py && python3 src/arima_model.py && python3 src/xgb_model.py && python3 src/anomaly.py
```

## Status: working end to end

Checked on 2026-12-24. That day's scheduled runs finished without retries:

| Time (Tashkent) | Airflow DAG | Result |
| --- | --- | --- |
| 16:00 | `cbu_currency_pipeline` | 74 currencies loaded, dbt models rebuilt and tested, in 10 seconds |
| 16:30 | `fx_predict_daily` | next USD forecast saved, in 2 seconds |

`fx_retrain_weekly` last ran on Monday 2026-12-21. All 36 dbt tests pass, and the API and dashboard are up.

| Currency | Rate (UZS) | Date |
| --- | --- | --- |
| USD | 12,064.88 | 2026-12-24 |
| EUR | 12,886.50 | 2026-12-24 |
| RUB | 145.87 | 2026-12-24 |

The warehouse holds 120,701 rates from 2016-12-27 to 2026-12-24. Loading the same day again updates its rows instead of adding copies.

The main DAG in the Airflow UI (screenshot from the first full run, 2026-11-26):

![Airflow DAG run with all tasks green](docs/airflow-dag-run.png)

## Stack

| Layer | Tool | Role |
| --- | --- | --- |
| Extract | CBU JSON API | Official UZS rates |
| Load | Python + Postgres | Idempotent upsert into `raw` |
| Transform | dbt | Staging + marts + tests |
| Orchestrate | Airflow 2.10 | Daily load and forecast, weekly retrain, retries |
| Model | statsmodels (ARIMA), XGBoost | Forecast the next USD rate |
| Track | MLflow | Compare model experiments |
| Serve | FastAPI + Streamlit | Forecast API and dashboard |
| Runtime | Docker Compose | Postgres, Airflow, API and dashboard |

## Quick start

```bash
make up
```

Airflow UI: [http://localhost:8080](http://localhost:8080)  
Login: `admin` / `admin`

Trigger the first run (the daily schedule is 16:00 Tashkent time):

```bash
make trigger
```

Host Postgres is published on **5433** so it does not collide with a local Postgres on 5432.

Inspect warehouse tables:

```bash
make psql
-- \dt raw.*
-- \dt marts.*
-- select currency_code, rate_uzs, rate_date from marts.fct_fx_daily where currency_code in ('USD','EUR','RUB') order by rate_date desc;
```

Stop:

```bash
make down
```

## Forecast API

```bash
docker compose up -d --build api
curl "http://localhost:8000/forecast?currency=USD&days=7"
```

Returns the next `days` published rates (1 to 30) with a 95% range, from the ARIMA model that Airflow retrains weekly. Only USD has a trained model so far; other currencies return 404. Dates are estimated from the weekdays the bank published on recently. Interactive docs: [http://localhost:8000/docs](http://localhost:8000/docs)

## Dashboard

```bash
docker compose up -d --build api dashboard
```

Open [http://localhost:8501](http://localhost:8501). It shows the USD history from Postgres and asks the API above for the forecast. If the API is down, the history still works.

![Dashboard with USD history and forecast](docs/images/dashboard.png)

## Data model

```
raw.cbu_fx_rates          # landing, PK (rate_date, currency_code)
        │
staging.stg_cbu_rates     # typed, uzs_per_unit = rate / nominal
        │
   ┌────┴────────┬──────────────────┐
dim_currency  fct_fx_daily  fct_fx_calendar_daily   # one row per calendar day, gaps forward-filled
                                    │
                             fct_fx_features         # lags, rolling mean/std, % change
```

Duplicates are blocked at load time with `ON CONFLICT (rate_date, currency_code) DO UPDATE`. Re-running the DAG for the same day overwrites the snapshot instead of inserting a second copy.

## Interview talking points

- **Scheduling:** DAG runs daily at 16:00 Asia/Tashkent because CBU typically publishes the next official rates in the afternoon. `catchup=False` avoids a surprise backfill on first boot; set it to `True` to replay history.
- **Failures:** extract has 3 retries with exponential backoff and a 5-minute timeout. An empty or non-JSON CBU response fails the task instead of writing junk.
- **Duplicates:** warehouse primary key plus upsert. dbt also asserts grain uniqueness on `fct_fx_daily`.
- **Data quality:** not-null tests, custom `positive_value` tests (rate > 0), and a singular uniqueness test. `dbt test` is a hard gate after `dbt run`.

## Problems found on the first real run

The first version of this project had never been run end to end. Running it exposed four bugs:

| Problem | Symptom | Fix |
| --- | --- | --- |
| Wrong package version | `pip` failed: `dbt-postgres==1.8.8` does not exist (1.8.8 is a **dbt-core** version) | Pinned `dbt-core==1.8.9` and `dbt-postgres==1.8.2`. Pinning dbt-core matters: unpinned, pip picked a dbt 2.0 pre-release. |
| Unneeded system packages | Build hung on `apt-get update` waiting for a slow mirror | Removed the `gcc` / `libpq-dev` step. `psycopg2-binary` ships prebuilt, so nothing needs compiling. Smaller image, faster build. |
| Same image built three times | Three parallel builds stuck at `0 / 0` progress | Added `image: cbu-airflow:latest` to the shared Airflow config, so it is built once and reused by init, webserver and scheduler. |
| Container user had no name | `airflow-init` crashed with `getpwuid(): uid not found: 501`, yet reported success | Run Airflow as its built-in UID `50000`, and added `set -e` to the init script so a failing step now fails the container. |

Lesson: code that has never run is not finished. And a setup script without `set -e` can hide a crash behind a green status.

## What I learned

- **Look at the data before modelling.** The bank published USD rates weekly before 2021-02-17 and daily after. "Change since the last row" meant a week in one part and a day in the other, so the models train only on the daily part.
- **A wrong answer without an error is worse than a crash.** With the wrong date format, the CBU API returns today's rate and no error. So the pipeline stores the date written inside the response, not the date it asked for.
- **Always compare with a simple baseline.** An error of 25.8 UZS means little alone. Next to "tomorrow = today" (29.6), it shows that ARIMA helps, but only a little.
- **A more complex model is not always better.** ARIMA, with 5 learned numbers, scored slightly better than an untuned XGBoost with 300 trees.
- **Test the uncertainty too.** The "95%" range missed 9.1% of real rates. Without checking, I would have trusted it too much.
- **Pin versions and test in the real container.** The API worked on my Mac and crashed in Docker, because `pip` had installed a newer `pandas`. The dashboard had the same kind of problem with `pyarrow`, while Docker called it "healthy".

What I would improve next: score the 7-day forecasts, widen the 95% range, add a holiday calendar, and train models for EUR and RUB.

## CBU API

- Latest: `https://cbu.uz/en/arkhiv-kursov-valyut/json/`
- One day: `https://cbu.uz/en/arkhiv-kursov-valyut/json/all/YYYY-MM-DD/`

The date format matters: `dd.mm.yyyy` is silently ignored and the API answers with the latest rates instead of an error.

`Rate` is UZS for `Nominal` units of the foreign currency (JPY/IDR sometimes use 10). The mart exposes both published `rate_uzs` and `uzs_per_unit`.
