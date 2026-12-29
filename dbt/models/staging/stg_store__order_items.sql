with source as (
    select * from {{ source('store', 'order_items') }}
),

deduplicated as (
    select *
    from source
    qualify row_number() over (partition by order_id, line_number order by _loaded_at desc) = 1
)

select
    order_id,
    cast(line_number as integer)            as line_number,
    product_id,
    cast(quantity as integer)               as quantity,
    cast(unit_price as decimal(12, 2))      as unit_price,
    _loaded_at                              as loaded_at
from deduplicated
