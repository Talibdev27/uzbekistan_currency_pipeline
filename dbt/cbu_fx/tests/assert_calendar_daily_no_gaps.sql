-- Each currency must have exactly one row per day: no duplicates and no
-- missing days between its first and last date. Returns the broken currencies.
select
    currency_code,
    count(*)                                            as row_count,
    count(distinct calendar_date)                       as distinct_days,
    max(calendar_date) - min(calendar_date) + 1         as expected_days
from {{ ref('fct_fx_calendar_daily') }}
group by currency_code
having count(*) <> max(calendar_date) - min(calendar_date) + 1
    or count(distinct calendar_date) <> count(*)
