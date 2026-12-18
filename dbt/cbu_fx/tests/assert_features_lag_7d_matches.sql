-- lag_7d must equal the rate exactly 7 calendar days earlier.
-- Returns the rows where it does not (a wrong window would show up here).
select f.currency_code, f.calendar_date, f.lag_7d, past.uzs_per_unit as rate_7_days_ago
from {{ ref('fct_fx_features') }} f
join {{ ref('fct_fx_calendar_daily') }} past
  on past.currency_code = f.currency_code
 and past.calendar_date = f.calendar_date - 7
where f.lag_7d is distinct from past.uzs_per_unit
