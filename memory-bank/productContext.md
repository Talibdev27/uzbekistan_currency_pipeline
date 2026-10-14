# Product context

Banks keep an official FX table so every product (cards, loans, treasury, reporting) uses the same rate for a given day.

This project copies that idea at small scale:

1. Ingest the official CBU snapshot for a day.
2. Store it so reruns do not create duplicate rows.
3. Publish clean marts analysts can query (`dim_currency`, `fct_fx_daily`).
4. Fail loudly when rates are missing, non-positive, or duplicated.

User experience for the operator is: `make up`, open Airflow at localhost:8080, trigger or wait for the daily DAG, query Postgres.
