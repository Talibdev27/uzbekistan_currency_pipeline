# Uzbekistan Currency Pipeline

Daily FX pipeline: **CBU public API → PostgreSQL → dbt → Airflow**, all in Docker.

This is a small version of a bank DWH flow: data arrives, is stored reliably, is cleaned, is tested, and runs on a schedule.

## Status: working end to end

Verified on 2026-11-26: all three tasks (`extract_and_load` → `dbt_run` → `dbt_test`) succeed in about 40 seconds and load 74 currencies.

![Airflow DAG run with all tasks green](docs/airflow-dag-run.png)

| Currency | Rate (UZS) | Date |
| --- | --- | --- |
| USD | 11,987.89 | 2026-11-26 |
| EUR | 13,114.75 | 2026-11-26 |
| RUB | 145.41 | 2026-11-26 |

The DAG ran twice for the same day (one scheduled run on startup, one manual trigger), and the warehouse still holds exactly 74 rows for 2026-11-26. The upsert is idempotent in practice, not just on paper.

## Stack

| Layer | Tool | Role |
| --- | --- | --- |
| Extract | CBU JSON API | Official UZS rates |
| Load | Python + Postgres | Idempotent upsert into `raw` |
| Transform | dbt | Staging + marts + tests |
| Orchestrate | Airflow 2.10 | Daily schedule, retries, DAG order |
| Runtime | Docker Compose | Postgres + webserver + scheduler |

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
   ┌────┴────┐
dim_currency  fct_fx_daily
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

## CBU API

- Latest: `https://cbu.uz/en/arkhiv-kursov-valyut/json/`
- One day: `https://cbu.uz/en/arkhiv-kursov-valyut/json/all/YYYY-MM-DD/`

The date format matters: `dd.mm.yyyy` is silently ignored and the API answers with the latest rates instead of an error.

`Rate` is UZS for `Nominal` units of the foreign currency (JPY/IDR sometimes use 10). The mart exposes both published `rate_uzs` and `uzs_per_unit`.
