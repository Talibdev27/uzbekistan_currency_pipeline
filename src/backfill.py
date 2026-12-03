"""Backfill historical CBU FX rates, one day at a time.

Step 4b: call the CBU API for each day and print the USD rate (no DB load yet).
"""

from datetime import date, timedelta
import time

import cbu_extract

start = date(2024, 1, 1)
end = date(2024, 1, 10)

day = start
while day <= end:
    payload = cbu_extract.fetch_rates(day, strict=True)
    usd = [row for row in payload if row["Ccy"] == "USD"]
    if usd:
        print(day, "->", usd[0]["Date"], usd[0]["Rate"])
    time.sleep(0.5)
    day = day + timedelta(days=1)
