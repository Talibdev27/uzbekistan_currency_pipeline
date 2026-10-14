# System patterns

```
CBU JSON API
    → Airflow PythonOperator (extract + upsert)
    → Postgres raw.cbu_fx_rates
    → dbt run (staging views, marts tables)
    → dbt test (quality gate)
```

- **Idempotent load:** primary key `(rate_date, currency_code)` with upsert.
- **Custom dbt schemas:** `generate_schema_name` writes to `staging` / `marts` instead of `staging_staging`.
- **Executor:** Airflow LocalExecutor. One Postgres instance hosts both Airflow metadata (`airflow`) and the warehouse (`warehouse`).
- **Quality:** generic not-null/unique tests plus custom `positive_value` and a singular grain test.
