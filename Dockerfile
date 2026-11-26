FROM apache/airflow:2.10.4-python3.12

# psycopg2-binary ships prebuilt wheels, so no compiler or libpq-dev is needed.
COPY requirements.txt /requirements.txt
RUN pip install --no-cache-dir -r /requirements.txt
