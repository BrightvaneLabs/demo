-- A refund can never exceed what the customer paid for the order.
select order_id, gross_revenue, refund_amount
from {{ ref('fct_orders') }}
where refund_amount > gross_revenue + 0.01
