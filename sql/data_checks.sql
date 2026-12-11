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
