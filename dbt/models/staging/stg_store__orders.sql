with source as (
    select * from {{ source('store', 'orders') }}
),

-- the source re-delivers some orders; keep the latest extract of each
deduplicated as (
    select *
    from source
    qualify row_number() over (partition by order_id order by cast(_extracted_at as timestamp) desc) = 1
)

select
    order_id,
    customer_hash,
    cast(ordered_at as timestamp)                       as ordered_at,
    case lower(trim(channel))
        when 'facebook' then 'meta'
        when 'google ads' then 'google'
        else lower(trim(channel))
    end                                                 as channel,
    lower(trim(status))                                 as status,
    upper(trim(currency))                               as currency_code,
    cast(discount_amount as decimal(12, 2))             as discount_amount,
    cast(shipping_charged as decimal(12, 2))            as shipping_charged,
    cast(shipping_cost as decimal(12, 2))               as shipping_cost,
    cast(_extracted_at as timestamp)                    as extracted_at,
    _loaded_at                                          as loaded_at
from deduplicated
