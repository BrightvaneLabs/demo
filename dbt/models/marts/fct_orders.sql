with orders as (
    select * from {{ ref('stg_store__orders') }}
),

lines as (
    select
        order_id,
        sum(quantity)               as item_count,
        sum(line_revenue)           as gross_revenue,
        sum(line_cogs)              as cogs,
        sum(line_refund_amount)     as refund_amount
    from {{ ref('fct_order_items') }}
    group by 1
),

joined as (
    select
        orders.*,
        lines.item_count,
        lines.gross_revenue,
        lines.cogs,
        lines.refund_amount
    from orders
    inner join lines using (order_id)
)

select
    {{ sk(['order_id']) }}                                                      as order_sk,
    {{ sk(['customer_hash']) }}                                                 as customer_sk,
    order_id,
    ordered_at,
    cast(ordered_at as date)                                                    as order_date,
    channel,
    status,
    currency_code,
    item_count,
    gross_revenue,
    cast(discount_amount as double)                                             as discount_amount,
    gross_revenue - discount_amount                                             as net_revenue,
    cogs,
    cast(shipping_charged as double)                                            as shipping_charged,
    cast(shipping_cost as double)                                               as shipping_cost,
    refund_amount,
    -- what the order earns after product cost, shipping and refunds (ad spend is handled in the marts)
    gross_revenue - discount_amount + shipping_charged - cogs - shipping_cost - refund_amount as gross_profit,
    status = 'completed'
        and row_number() over (
            partition by customer_hash, status = 'completed' order by ordered_at
        ) = 1                                                                   as is_first_order
from joined
