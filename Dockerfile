FROM apache/airflow:2.10.4-python3.12

# psycopg2-binary ships prebuilt wheels, so no gcc/libpq-dev needed.
# Pin apache-airflow so pip never silently up/downgrades the base install.
COPY requirements.txt /requirements.txt
RUN pip install --no-cache-dir "apache-airflow==${AIRFLOW_VERSION}" -r /requirements.txt \
    && pip check

# dbt lives in its own venv: its protobuf/dependency pins conflict with Airflow's.
COPY requirements-dbt.txt /requirements-dbt.txt
RUN python -m venv /home/airflow/dbt-venv \
    && /home/airflow/dbt-venv/bin/pip install --no-cache-dir -r /requirements-dbt.txt \
    && /home/airflow/dbt-venv/bin/dbt --version
ENV PATH="${PATH}:/home/airflow/dbt-venv/bin"
