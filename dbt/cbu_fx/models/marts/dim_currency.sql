select
    currency_code,
    max(numeric_code) as numeric_code,
    max(currency_name_en) as currency_name_en,
    max(currency_name_uz) as currency_name_uz,
    max(currency_name_ru) as currency_name_ru
from {{ ref('stg_cbu_rates') }}
group by currency_code
