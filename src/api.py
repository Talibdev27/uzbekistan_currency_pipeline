"""Forecast API (FastAPI). Reads the saved ARIMA model and the rates from Postgres; never writes.

    GET /health
    GET /forecast?currency=USD&days=7      days = how many published rates ahead (1 to 30)
Interactive docs: http://localhost:8000/docs
"""

import psycopg2
from fastapi import FastAPI, HTTPException, Query

from cbu_extract import warehouse_dsn
from forecast_job import make_forecast

app = FastAPI(title="UZS exchange rate forecast")


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/forecast")
def forecast(currency: str = Query("USD", pattern="^[A-Za-z]{3}$"), days: int = Query(7, ge=1, le=30)):
    currency = currency.upper()
    conn = psycopg2.connect(warehouse_dsn())
    try:
        with conn.cursor() as cur:
            result = make_forecast(cur, currency, steps=days)
    except LookupError as err:                       # we only train USD so far
        raise HTTPException(status_code=404, detail=str(err))
    finally:
        conn.close()                                 # "with conn" would not close it
    return {"currency": currency, **result}
