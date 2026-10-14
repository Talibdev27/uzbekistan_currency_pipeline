with source as (
    select * from {{ source('raw', 'cbu_fx_rates') }}
)

select
    currency_code,
    numeric_code,
    currency_name_en,
    currency_name_uz,
    currency_name_ru,
    nominal::numeric(18, 6) as nominal,
    rate_uzs::numeric(18, 6) as rate_uzs,
    (rate_uzs::numeric / nullif(nominal::numeric, 0))::numeric(18, 6) as uzs_per_unit,
    diff::numeric(18, 6) as daily_diff,
    rate_date,
    loaded_at
from source
