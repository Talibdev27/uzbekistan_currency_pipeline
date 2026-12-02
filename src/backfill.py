"""Backfill historical CBU FX rates, one day at a time.

Step 4a: walk through a date range (no API calls yet).
"""

from datetime import date, timedelta

start = date(2024, 1, 1)
end = date(2024, 1, 10)

day = start
while day <= end:
    print(day)
    day = day + timedelta(days=1)
