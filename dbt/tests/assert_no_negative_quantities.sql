-- Quantities and prices must be positive.
select order_id, line_number, quantity, unit_price
from {{ ref('stg_store__order_items') }}
where quantity <= 0 or unit_price < 0
