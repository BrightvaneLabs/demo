with source as (
    select * from {{ source('store', 'products') }}
),

deduplicated as (
    select *
    from source
    qualify row_number() over (partition by product_id order by _loaded_at desc) = 1
)

select
    product_id,
    trim(product_name)                      as product_name,
    trim(category)                          as category,
    cast(list_price as decimal(12, 2))      as list_price,
    cast(unit_cost as decimal(12, 2))       as unit_cost,
    cast(launched_on as date)               as launched_on,
    _loaded_at                              as loaded_at
from deduplicated
