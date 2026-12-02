"""Extract CBU FX rates and upsert into PostgreSQL (idempotent)."""

from __future__ import annotations

import json
import logging
import os
from datetime import date, datetime, timezone
from typing import Any

import psycopg2
import requests
from psycopg2.extras import execute_values

logger = logging.getLogger(__name__)

CBU_API_BASE = os.getenv(
    "CBU_API_BASE", "https://cbu.uz/en/arkhiv-kursov-valyut/json"
)
REQUEST_TIMEOUT = 30


def warehouse_dsn() -> str:
    return (
        f"host={os.getenv('WAREHOUSE_HOST', 'postgres')} "
        f"port={os.getenv('WAREHOUSE_PORT', '5432')} "
        f"dbname={os.getenv('WAREHOUSE_DB', 'warehouse')} "
        f"user={os.getenv('WAREHOUSE_USER', 'warehouse')} "
        f"password={os.getenv('WAREHOUSE_PASSWORD', 'warehouse')}"
    )


def fetch_rates(rate_date: date, strict: bool = False) -> list[dict[str, Any]]:
    """Pull one day's published CBU rates.

    Dated URL:  {base}/all/yyyy-mm-dd/  (dd.mm.yyyy is silently ignored by CBU)
    Fallback:   {base}/  (latest published snapshot)

    strict=True skips the fallback and returns [] instead, so a historical
    backfill never loads today's rates under an old date.
    """
    dated_url = f"{CBU_API_BASE}/all/{rate_date.isoformat()}/"
    response = requests.get(dated_url, timeout=REQUEST_TIMEOUT)
    if response.status_code == 200 and response.text.strip().startswith("["):
        payload = response.json()
        if payload:
            logger.info("Fetched %s rows from %s", len(payload), dated_url)
            return payload

    if strict:
        logger.warning("No data for %s (strict mode, no fallback)", dated_url)
        return []

    latest_url = f"{CBU_API_BASE}/"
    response = requests.get(latest_url, timeout=REQUEST_TIMEOUT)
    response.raise_for_status()
    payload = response.json()
    if not payload:
        raise ValueError(f"CBU API returned empty payload from {latest_url}")
    logger.warning(
        "Dated URL empty (%s); using latest snapshot with %s rows",
        dated_url,
        len(payload),
    )
    return payload


def parse_rate_date(value: str) -> date:
    return datetime.strptime(value, "%d.%m.%Y").date()


def normalize_rows(payload: list[dict[str, Any]]) -> list[tuple]:
    rows = []
    for item in payload:
        if not item.get("Ccy") or not item.get("Date") or item.get("Rate") in (None, ""):
            continue
        rows.append(
            (
                int(item["id"]) if item.get("id") is not None else None,
                item["Ccy"].strip().upper(),
                str(item.get("Code") or ""),
                item.get("CcyNm_EN"),
                item.get("CcyNm_UZ"),
                item.get("CcyNm_RU"),
                float(item["Nominal"]),
                float(item["Rate"]),
                float(item["Diff"]) if item.get("Diff") not in (None, "") else None,
                parse_rate_date(item["Date"]),
                json.dumps(item),
            )
        )
    if not rows:
        raise ValueError("No usable FX rows after validation")
    return rows


UPSERT_SQL = """
INSERT INTO raw.cbu_fx_rates (
    cbu_id, currency_code, numeric_code,
    currency_name_en, currency_name_uz, currency_name_ru,
    nominal, rate_uzs, diff, rate_date, source_payload, loaded_at
)
VALUES %s
ON CONFLICT (rate_date, currency_code) DO UPDATE SET
    cbu_id = EXCLUDED.cbu_id,
    numeric_code = EXCLUDED.numeric_code,
    currency_name_en = EXCLUDED.currency_name_en,
    currency_name_uz = EXCLUDED.currency_name_uz,
    currency_name_ru = EXCLUDED.currency_name_ru,
    nominal = EXCLUDED.nominal,
    rate_uzs = EXCLUDED.rate_uzs,
    diff = EXCLUDED.diff,
    source_payload = EXCLUDED.source_payload,
    loaded_at = NOW()
"""


def load_rates(rows: list[tuple]) -> int:
    with psycopg2.connect(warehouse_dsn()) as conn:
        with conn.cursor() as cur:
            execute_values(
                cur,
                UPSERT_SQL,
                [row + (datetime.now(timezone.utc),) for row in rows],
                template=(
                    "(%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb, %s)"
                ),
            )
        conn.commit()
    return len(rows)


def run(rate_date: date | None = None) -> dict[str, Any]:
    target_date = rate_date or date.today()
    payload = fetch_rates(target_date)
    rows = normalize_rows(payload)
    loaded = load_rates(rows)
    unique_dates = sorted({row[9] for row in rows})
    return {
        "requested_date": target_date.isoformat(),
        "published_dates": [d.isoformat() for d in unique_dates],
        "rows_upserted": loaded,
    }


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    print(json.dumps(run(), indent=2))
