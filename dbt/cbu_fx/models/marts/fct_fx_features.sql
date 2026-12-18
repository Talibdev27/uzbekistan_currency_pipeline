-- ML feature table: one row per currency per calendar day.
-- Built on fct_fx_calendar_daily, where one row always means one day,
-- so lag(x, 7) really is "7 days ago" in every year (weekly era included).
-- Every feature only looks at the current day and the past: no future leakage.

with base as (
    select currency_code, calendar_date, uzs_per_unit, is_published, days_since_published
    from {{ ref('fct_fx_calendar_daily') }}
),

lagged as (
    select
        *,
        lag(uzs_per_unit, 1)  over w as lag_1d,    -- rate yesterday
        lag(uzs_per_unit, 7)  over w as lag_7d,    -- rate one week ago
        lag(uzs_per_unit, 30) over w as lag_30d,   -- rate 30 days ago
        avg(uzs_per_unit)         over (w rows between 6 preceding and current row)  as rolling_mean_7d,
        stddev_samp(uzs_per_unit) over (w rows between 6 preceding and current row)  as rolling_std_7d,
        avg(uzs_per_unit)         over (w rows between 29 preceding and current row) as rolling_mean_30d,
        stddev_samp(uzs_per_unit) over (w rows between 29 preceding and current row) as rolling_std_30d,
        row_number() over w as day_number          -- 1 = this currency's first day
    from base
    window w as (partition by currency_code order by calendar_date)
)

select
    currency_code,
    calendar_date,
    uzs_per_unit,
    is_published,
    days_since_published,
    lag_1d,
    lag_7d,
    lag_30d,
    round(100 * (uzs_per_unit / nullif(lag_1d, 0) - 1), 4) as pct_change_1d,
    round(100 * (uzs_per_unit / nullif(lag_7d, 0) - 1), 4) as pct_change_7d,
    rolling_mean_7d,
    rolling_std_7d,
    rolling_mean_30d,
    rolling_std_30d,
    extract(isodow from calendar_date)::int as day_of_week,  -- 1 = Monday ... 7 = Sunday
    extract(month from calendar_date)::int  as month,
    day_number > 30 as has_full_history  -- true once lag_30d and the 30-day window are complete
from lagged
