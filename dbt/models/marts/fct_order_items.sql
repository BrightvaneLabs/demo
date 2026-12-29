with items as (
    select * from {{ ref('stg_store__order_items') }}
),

orders as (
    select * from {{ ref('stg_store__orders') }}
),

products as (
    select * from {{ ref('stg_store__products') }}
),

refunds as (
    select order_id, line_number, sum(refund_amount) as refund_amount
    from {{ ref('stg_store__refunds') }}
    group by 1, 2
),

lines as (
    select
        items.order_id,
        items.line_number,
        items.product_id,
        orders.customer_hash,
        orders.ordered_at,
        orders.channel,
        orders.status,
        items.quantity,
        items.unit_price,
        cast(items.quantity * items.unit_price as double)                       as line_revenue,
        cast(items.quantity * products.unit_cost as double)                     as line_cogs,
        cast(orders.discount_amount as double)                                  as order_discount,
        cast(coalesce(refunds.refund_amount, 0) as double)                      as line_refund_amount
    from items
    inner join orders using (order_id)
    inner join products using (product_id)
    left join refunds using (order_id, line_number)
)

select
    {{ sk(['order_id', 'line_number']) }}                                       as order_item_sk,
    {{ sk(['order_id']) }}                                                      as order_sk,
    {{ sk(['product_id']) }}                                                    as product_sk,
    {{ sk(['customer_hash']) }}                                                 as customer_sk,
    order_id,
    line_number,
    ordered_at,
    cast(ordered_at as date)                                                    as order_date,
    channel,
    status,
    quantity,
    unit_price,
    line_revenue,
    -- order-level discount shared across lines in proportion to their revenue
    order_discount * line_revenue / nullif(sum(line_revenue) over (partition by order_id), 0)   as line_discount,
    line_revenue
        - order_discount * line_revenue / nullif(sum(line_revenue) over (partition by order_id), 0) as line_net_revenue,
    line_cogs,
    line_refund_amount
from lines
