-- One row per currency per CALENDAR day (weekends and holidays included).
-- Before 2021-02-17 the CBU published once a week, after that every working day.
-- Here every day gets the last published rate ("forward fill"), so one row
-- always means one day. This is the base for the ML lag features.

with rates as (
    select currency_code, rate_date, uzs_per_unit
    from {{ ref('stg_cbu_rates') }}
),

calendar as (   -- every day from each currency's first rate to the newest rate in the table
    select r.currency_code, d::date as calendar_date
    from (select currency_code, min(rate_date) as first_date from rates group by currency_code) r
    cross join lateral generate_series(r.first_date, (select max(rate_date) from rates), interval '1 day') d
),

joined as (     -- days with no published rate get uzs_per_unit = null
    select c.currency_code,
           c.calendar_date,
           r.rate_date,
           r.uzs_per_unit,
           count(r.uzs_per_unit) over (partition by c.currency_code order by c.calendar_date) as fill_group
    from calendar c
    left join rates r
      on r.currency_code = c.currency_code
     and r.rate_date = c.calendar_date
)

select
    currency_code,
    calendar_date,
    first_value(uzs_per_unit) over (partition by currency_code, fill_group order by calendar_date) as uzs_per_unit,
    rate_date is not null as is_published,  -- true = the bank published a rate on this exact day
    calendar_date - max(rate_date) over (partition by currency_code, fill_group) as days_since_published
from joined
