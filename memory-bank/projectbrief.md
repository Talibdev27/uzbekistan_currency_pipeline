# Project brief

Build a local, Dockerized FX data warehouse pipeline for Uzbekistan.

## Goal

Pull Central Bank of Uzbekistan exchange rates daily, store them in PostgreSQL, transform them with dbt, and schedule the whole flow with Airflow.

## Why

This is a miniature bank DWH: ingest, persist, clean, test, and run on a clock. The project exists so the owner can operate a real pipeline and talk about scheduling, failures, duplicates, and data quality in interviews.

## Scope

- CBU public JSON API as the only source
- Postgres schemas `raw`, `staging`, `marts`
- Airflow DAG with extract/load → dbt run → dbt test
- Docker Compose as the only supported runtime
