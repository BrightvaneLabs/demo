select
    {{ sk(['product_id']) }}    as product_sk,
    product_id,
    product_name,
    category,
    list_price,
    unit_cost,
    launched_on
from {{ ref('stg_store__products') }}
