# Tech context

- Docker Compose v2, Docker 28+
- PostgreSQL 16
- Apache Airflow 2.10.4 (Python 3.12 image)
- dbt-core 1.8.9 + dbt-postgres 1.8.2 (isolated venv at `/home/airflow/dbt-venv`, on PATH)
- Python: requests, psycopg2
- Host ports: Airflow 8080, Postgres 5433 (container still listens on 5432)
- UI login: admin / admin (local only)
- Warehouse DSN inside Compose: `postgresql://warehouse:warehouse@postgres:5432/warehouse`
- CBU API: `https://cbu.uz/en/arkhiv-kursov-valyut/json/`
