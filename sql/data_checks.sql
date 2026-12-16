-- Data quality checks for raw.cbu_fx_rates after a backfill.
-- Run: docker compose exec -T postgres psql -U warehouse -d warehouse -f - < sql/data_checks.sql

-- 1. Coverage: how many days, and which range, per main currency
select currency_code,
       count(*)        as days,
       min(rate_date)  as first_day,
       max(rate_date)  as last_day
from raw.cbu_fx_rates
where currency_code in ('USD', 'EUR', 'RUB')
group by currency_code
order by currency_code;

-- 2. Duplicates: the same (date, currency) twice. Expect 0 rows.
select rate_date, currency_code, count(*)
from raw.cbu_fx_rates
group by rate_date, currency_code
having count(*) > 1;

-- 3. Missing days for USD, per year and weekday.
--    Each year only counts gaps between ITS OWN first and last USD day,
--    so years we have not loaded yet are not reported as "missing".
with year_ranges as (
    select extract(year from rate_date)::int as yr,
           min(rate_date) as first_day,
           max(rate_date) as last_day
    from raw.cbu_fx_rates
    where currency_code = 'USD'
    group by yr
),
all_days as (
    select yr, generate_series(first_day, last_day, interval '1 day')::date as d
    from year_ranges
)
select yr                       as year,
       extract(isodow from d)   as weekday,   -- 1 = Monday ... 7 = Sunday
       count(*)                 as missing_days
from all_days
left join raw.cbu_fx_rates r
       on r.rate_date = all_days.d and r.currency_code = 'USD'
where r.rate_date is null
group by yr, weekday
order by yr, weekday;

-- 4. Bad values: zero or negative rates. Expect 0 rows.
select rate_date, currency_code, rate_uzs
from raw.cbu_fx_rates
where rate_uzs <= 0;

-- 5. Biggest day-to-day USD moves (in %). Big jumps are either real events
--    (like the 2017-09-05 devaluation) or bad data worth a closer look.
--    days_gap > 4 means the jump crosses a hole in our data, not one real day.
with usd as (
    select rate_date,
           rate_uzs,
           lag(rate_uzs) over (order by rate_date) as prev_rate,  -- previous published day
           lag(rate_date) over (order by rate_date) as prev_date
    from raw.cbu_fx_rates
    where currency_code = 'USD'
)
select rate_date,
       rate_date - prev_date as days_gap,
       prev_rate,
       rate_uzs,
       round(100 * (rate_uzs - prev_rate) / prev_rate, 2) as pct_change
from usd
where prev_rate is not null
order by abs(rate_uzs - prev_rate) / prev_rate desc
limit 10;

-- 6. Holes: USD rates more than 4 days apart. A normal weekend or holiday
--    gives a gap of 1-4 days; anything longer is either a range we never
--    loaded or a period when the bank published less often (early 2021: weekly).
with usd as (
    select rate_date,
           lag(rate_date) over (order by rate_date) as prev_date  -- previous USD day we have
    from raw.cbu_fx_rates
    where currency_code = 'USD'
)
select prev_date,
       rate_date,
       rate_date - prev_date as days_gap
from usd
where rate_date - prev_date > 4
order by prev_date;

-- 7. Freshness: how old is the newest USD rate? More than 4 days old
--    means the daily DAG (or a backfill) is behind.
select max(rate_date)                as newest_usd_day,
       current_date - max(rate_date) as days_old
from raw.cbu_fx_rates
where currency_code = 'USD';

-- 8. Weekday pattern per month (last 12 months): USD rows on each weekday.
--    Normally Mon-Fri have rows and Sat/Sun are ~0. If the pattern shifts
--    (e.g. Sat filled, Mon empty), the bank changed how it dates its rates.
select to_char(rate_date, 'YYYY-MM')                     as month,
       count(*) filter (where extract(isodow from rate_date) = 1) as mon,
       count(*) filter (where extract(isodow from rate_date) = 2) as tue,
       count(*) filter (where extract(isodow from rate_date) = 3) as wed,
       count(*) filter (where extract(isodow from rate_date) = 4) as thu,
       count(*) filter (where extract(isodow from rate_date) = 5) as fri,
       count(*) filter (where extract(isodow from rate_date) = 6) as sat,
       count(*) filter (where extract(isodow from rate_date) = 7) as sun
from raw.cbu_fx_rates
where currency_code = 'USD'
  and rate_date > current_date - interval '12 months'
group by month
order by month;

-- 9. USD per year: how many days, the lowest/highest rate, and how much the
--    som lost (or gained) against USD from the first to the last day of the year.
--    A year with few days = not fully loaded yet; a huge pct = a big event.
select extract(year from rate_date)::int                        as year,
       count(*)                                                 as usd_days,
       min(rate_uzs)                                            as lowest,
       max(rate_uzs)                                            as highest,
       (array_agg(rate_uzs order by rate_date))[1]              as first_rate,
       (array_agg(rate_uzs order by rate_date desc))[1]         as last_rate,
       round(100 * ((array_agg(rate_uzs order by rate_date desc))[1]
                  / (array_agg(rate_uzs order by rate_date))[1] - 1), 2) as year_pct
from raw.cbu_fx_rates
where currency_code = 'USD'
group by year
order by year;
