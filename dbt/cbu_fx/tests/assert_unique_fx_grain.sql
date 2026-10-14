select
    rate_date,
    currency_code,
    count(*) as row_count
from {{ ref('fct_fx_daily') }}
group by rate_date, currency_code
having count(*) > 1
