# Uzbekistan Currency Pipeline

Daily FX pipeline: **CBU public API → PostgreSQL → dbt → Airflow**, all in Docker.

This is a small version of a bank DWH flow: data arrives, is stored reliably, is cleaned, is tested, and runs on a schedule.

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

## CBU API

- Latest: `https://cbu.uz/en/arkhiv-kursov-valyut/json/`
- One day: `https://cbu.uz/en/arkhiv-kursov-valyut/json/all/dd.mm.yyyy/`

`Rate` is UZS for `Nominal` units of the foreign currency (JPY/IDR sometimes use 10). The mart exposes both published `rate_uzs` and `uzs_per_unit`.
