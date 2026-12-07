"""Backfill historical CBU FX rates, one day at a time.

Step 4d: one bad day no longer stops the run; a summary prints at the end.

Run from the host machine:
    WAREHOUSE_HOST=localhost WAREHOUSE_PORT=5433 python3 src/backfill.py
"""

from datetime import date, timedelta
import time

import cbu_extract

start = date(2024, 1, 1)
end = date(2024, 1, 10)

saved_days = 0
empty_days = 0
failed_days = []

day = start
while day <= end:
    try:
        payload = cbu_extract.fetch_rates(day, strict=True)
        if payload:
            rows = cbu_extract.normalize_rows(payload)
            saved = cbu_extract.load_rates(rows)
            print(day, "-> saved", saved, "rows")
            saved_days += 1
        else:
            print(day, "-> no data")
            empty_days += 1
    except Exception as err:
        print(day, "-> FAILED:", err)
        failed_days.append(day)
    time.sleep(0.5)
    day = day + timedelta(days=1)

print("---- summary ----")
print("saved:", saved_days, "| empty:", empty_days, "| failed:", len(failed_days))
for d in failed_days:
    print("  failed:", d)
