"""Backfill historical CBU FX rates, one day at a time.

One bad day does not stop the run. Failed days get one retry at the end,
then a summary prints.

Run from the host machine:
    WAREHOUSE_HOST=localhost WAREHOUSE_PORT=5433 \
        python3 src/backfill.py --start 2024-02-01 --end 2024-02-05
"""

from datetime import date, timedelta
import argparse
import time

import cbu_extract

parser = argparse.ArgumentParser(description="Backfill CBU FX rates into Postgres")
parser.add_argument("--start", required=True, help="first day, YYYY-MM-DD")
parser.add_argument("--end", required=True, help="last day, YYYY-MM-DD")
args = parser.parse_args()
start = date.fromisoformat(args.start)
end = date.fromisoformat(args.end)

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
            print(day, "-> saved", saved, "rows", flush=True)
            saved_days += 1
        else:
            print(day, "-> no data", flush=True)
            empty_days += 1
    except Exception as err:
        print(day, "-> FAILED:", err, flush=True)
        failed_days.append(day)
    time.sleep(0.5)
    day = day + timedelta(days=1)

# Second chance: most failures are a slow API (timeouts), so retry each once.
still_failed = []
for day in failed_days:
    time.sleep(5)                                      # give the API a short rest
    try:
        payload = cbu_extract.fetch_rates(day, strict=True)
        rows = cbu_extract.normalize_rows(payload) if payload else []
        saved = cbu_extract.load_rates(rows) if rows else 0
        print(day, "-> retry OK, saved", saved, "rows", flush=True)
        saved_days += 1 if payload else 0
        empty_days += 0 if payload else 1
    except Exception as err:
        print(day, "-> retry FAILED:", err, flush=True)
        still_failed.append(day)
failed_days = still_failed

print("---- summary ----")
print("saved:", saved_days, "| empty:", empty_days, "| failed:", len(failed_days))
for d in failed_days:
    print("  failed:", d)
