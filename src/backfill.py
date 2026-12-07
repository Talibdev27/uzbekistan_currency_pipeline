"""Backfill historical CBU FX rates, one day at a time.

Step 4c: fetch each day's rates and upsert them into raw.cbu_fx_rates.

Run from the host machine:
    WAREHOUSE_HOST=localhost WAREHOUSE_PORT=5433 python3 src/backfill.py
"""

from datetime import date, timedelta
import time

import cbu_extract

start = date(2024, 1, 1)
end = date(2024, 1, 10)

day = start
while day <= end:
    payload = cbu_extract.fetch_rates(day, strict=True)
    if payload:
        rows = cbu_extract.normalize_rows(payload)
        saved = cbu_extract.load_rates(rows)
        print(day, "-> saved", saved, "rows")
    else:
        print(day, "-> no data")
    time.sleep(0.5)
    day = day + timedelta(days=1)
