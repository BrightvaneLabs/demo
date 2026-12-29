with source as (
    select * from {{ source('store', 'refunds') }}
),

deduplicated as (
    select *
    from source
    qualify row_number() over (partition by refund_id order by _loaded_at desc) = 1
)

select
    refund_id,
    order_id,
    cast(line_number as integer)            as line_number,
    product_id,
    cast(refunded_at as timestamp)          as refunded_at,
    cast(amount as decimal(12, 2))          as refund_amount,
    lower(trim(reason))                     as refund_reason,
    _loaded_at                              as loaded_at
from deduplicated
