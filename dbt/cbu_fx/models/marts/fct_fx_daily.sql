select
    rate_date,
    currency_code,
    nominal,
    rate_uzs,
    uzs_per_unit,
    daily_diff,
    loaded_at
from {{ ref('stg_cbu_rates') }}
