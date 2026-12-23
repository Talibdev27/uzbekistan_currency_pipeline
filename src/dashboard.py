"""Streamlit dashboard: USD history from Postgres + forecast from the API. Never writes.

Runs in Docker Compose (service "dashboard"): http://localhost:8501
"""

import os
from datetime import timedelta

import altair as alt
import pandas as pd
import psycopg2
import requests
import streamlit as st

from cbu_extract import warehouse_dsn

API_URL = os.getenv("API_URL", "http://localhost:8000")
PERIODS = {"3 months": 90, "1 year": 365, "All history": None}
COLORS = alt.Scale(domain=["Published rate", "Forecast"], range=["#257de0", "#f47230"])


@st.cache_data(ttl=600)                              # remember the answer for 10 minutes
def load_history():
    conn = psycopg2.connect(warehouse_dsn())
    try:
        with conn.cursor() as cur:
            cur.execute("""select calendar_date, uzs_per_unit::float8 from marts.fct_fx_features
                           where currency_code = 'USD' and is_published order by calendar_date""")
            rows = cur.fetchall()
    finally:
        conn.close()
    df = pd.DataFrame(rows, columns=["date", "rate"])
    return df.assign(date=pd.to_datetime(df["date"]))


@st.cache_data(ttl=600)
def load_forecast(days):
    response = requests.get(f"{API_URL}/forecast", params={"currency": "USD", "days": days}, timeout=30)
    response.raise_for_status()                      # an error code (404, 500...) becomes an exception
    df = pd.DataFrame(response.json()["points"])
    return df.assign(date=pd.to_datetime(df["date"]))


def draw_chart(history, forecast):
    x = alt.X("date:T", title=None)
    y = alt.Y("rate:Q", title="UZS for 1 USD", scale=alt.Scale(zero=False), axis=alt.Axis(format=",.0f"))
    tips = [alt.Tooltip("date:T", format="%a %d %b %Y"), alt.Tooltip("rate:Q", format=",.2f")]
    lines = history.assign(series="Published rate")
    if not forecast.empty:
        lines = pd.concat([lines, forecast.assign(series="Forecast")])
    line = alt.Chart(lines).mark_line(strokeWidth=2).encode(
        x, y, alt.Color("series:N", scale=COLORS, title=None, legend=alt.Legend(orient="top")))
    hover = alt.Chart(lines).mark_point(size=150, opacity=0).encode(x, y, tooltip=tips)   # invisible, easy to hit
    layers = [line, hover]
    if not forecast.empty:
        band = alt.Chart(forecast).mark_area(opacity=0.2, color="#f47230").encode(x, y="low_95:Q", y2="high_95:Q")
        layers.insert(0, band)
    return alt.layer(*layers).properties(height=420)


st.set_page_config(page_title="USD/UZS dashboard", layout="wide")
st.title("USD to UZS: history and forecast")

left, right = st.columns(2)
period = left.radio("History to show", list(PERIODS), horizontal=True)
days = right.slider("Published rates to forecast", 1, 30, 7)

history = load_history()
if history.empty:
    st.warning("No USD rates in the database yet. Run the Airflow pipeline first.")
    st.stop()

try:
    forecast = load_forecast(days)
except requests.RequestException:                    # API is down: still show the history
    st.warning("The forecast API is not answering, so only the history is shown.")
    forecast = pd.DataFrame(columns=["date", "forecast", "low_95", "high_95"])
forecast = forecast.rename(columns={"forecast": "rate"})

last, change = history.iloc[-1], history["rate"].diff().iloc[-1]
a, b = st.columns(2)
a.metric(f"Last published rate ({last['date']:%d %b %Y})", f"{last['rate']:,.2f}", f"{change:+,.2f} UZS",
         delta_color="off")                          # grey: a higher USD is not simply "good" or "bad"
if not forecast.empty:
    nxt = forecast.iloc[0]
    b.metric(f"Next rate, forecast ({nxt['date']:%d %b %Y})", f"{nxt['rate']:,.2f}")
    b.caption(f"95% range: {nxt['low_95']:,.0f} to {nxt['high_95']:,.0f}")

if PERIODS[period]:
    history = history[history["date"] >= last["date"] - timedelta(days=PERIODS[period])]
st.altair_chart(draw_chart(history, forecast), use_container_width=True)
st.caption("Orange area = 95% range. Dates are estimated from recent publishing weekdays. Not financial advice.")

with st.expander("Forecast as a table"):
    st.dataframe(forecast.assign(date=forecast["date"].astype(str)), hide_index=True)
