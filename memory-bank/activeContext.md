# Active context

Environment setup is the current focus: Docker stack, warehouse DDL, extract/load, dbt models, Airflow DAG, and first boot.

Decisions:

- One Compose file, LocalExecutor, no Redis/Celery.
- Dated CBU URL with fallback to the latest snapshot.
- DAG timezone Asia/Tashkent, 16:00 daily, catchup off.
- First user command is `make up`.
