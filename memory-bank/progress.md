# Progress

## Done

- Project scaffold with Memory Bank
- Docker Compose: Postgres + Airflow init/webserver/scheduler
- Raw table with upsert-friendly PK
- Extract/load Python module
- dbt project (`stg_cbu_rates`, `dim_currency`, `fct_fx_daily`) plus tests
- Daily DAG `cbu_currency_pipeline`

## Next

- Bring the stack up and confirm Airflow UI + first DAG run
- Optional: catchup/backfill for a date range
- Optional: simple Grafana/Metabase later (out of current scope)

## Known issues

- Postgres init scripts run only on an empty volume. `docker compose down -v` is required to recreate `warehouse` after changing `postgres/01-init.sh`.
