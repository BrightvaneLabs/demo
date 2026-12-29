with source as (
    select * from {{ source('store', 'customers') }}
),

deduplicated as (
    select *
    from source
    qualify row_number() over (partition by customer_hash order by _loaded_at desc) = 1
)

select
    customer_hash,
    cast(signed_up_at as timestamp)        as signed_up_at,
    upper(trim(country))                   as country_code,
    lower(trim(acquisition_channel))       as acquisition_channel,
    _loaded_at                             as loaded_at
from deduplicated
