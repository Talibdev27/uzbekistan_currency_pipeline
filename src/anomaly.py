"""Two ways to flag unusual USD rate days, and how much they agree.

1. Rolling z-score: how many "normal-sized moves" today's % change is,
   compared with the 30 published moves BEFORE it. Runs on the whole history.
2. ARIMA interval: the best ARIMA from src/arima_model.py gives a 95% range for
   each test day (2026); a real rate outside that range is flagged.

Run from the host machine:
    WAREHOUSE_HOST=localhost WAREHOUSE_PORT=5434 python3 src/anomaly.py
"""

import warnings

import pandas as pd
import psycopg2
from statsmodels.tsa.arima.model import ARIMA

from baseline import TEST_START, load_rates
from cbu_extract import warehouse_dsn

CURRENCY = "USD"
Z_WINDOW, Z_LIMIT = 30, 4.0        # compare with the last 30 moves; flag beyond 4 standard deviations
ARIMA_ORDER = (2, 1, 2)            # lowest AIC in src/arima_model.py
ALPHA = 0.05                       # 95% interval


def load_all_rates(currency):
    """Every published rate (weekly before 2021, daily after), oldest first."""
    query = """select calendar_date, uzs_per_unit from marts.fct_fx_features
               where currency_code = %s and is_published order by calendar_date"""
    with psycopg2.connect(warehouse_dsn()) as conn:
        with conn.cursor() as cur:
            cur.execute(query, (currency,))
            rows = cur.fetchall()
    return pd.Series([float(r[1]) for r in rows], index=pd.to_datetime([r[0] for r in rows]))


def zscore_flags(rates):
    change = rates.pct_change() * 100                        # % move since the last published rate
    past = change.shift(1).rolling(Z_WINDOW)                 # the 30 moves BEFORE today (not today)
    z = (change - past.mean()) / past.std()
    out = pd.DataFrame({"rate": rates, "change_pct": change, "z": z})
    return out[z.abs() > Z_LIMIT]


def arima_flags(rates):
    train = rates[rates.index < TEST_START]
    fitted = ARIMA(train.values, order=ARIMA_ORDER).fit()    # numbers learned from train only
    pred = fitted.apply(rates.values).get_prediction(start=len(train))   # one-step-ahead, test days
    low, high = pred.conf_int(alpha=ALPHA).T                 # the 95% range for each test day
    out = pd.DataFrame({"rate": rates.values[len(train):], "forecast": pred.predicted_mean,
                        "low": low, "high": high}, index=rates.index[len(train):])
    return out[(out["rate"] < out["low"]) | (out["rate"] > out["high"])], len(out)


if __name__ == "__main__":
    warnings.filterwarnings("ignore")                        # statsmodels fit warnings
    z = zscore_flags(load_all_rates(CURRENCY))
    print(f"z-score: {len(z)} days with |z| > {Z_LIMIT}")
    print(z.round(2).to_string())

    a, n_test = arima_flags(load_rates(CURRENCY))
    print(f"\nARIMA{ARIMA_ORDER}: {len(a)} of {n_test} test days outside the {1 - ALPHA:.0%} interval")
    print(a.round(1).to_string())

    both = z.index.intersection(a.index)
    print(f"\nflagged by both in the test period: {[d.date().isoformat() for d in both]}")
