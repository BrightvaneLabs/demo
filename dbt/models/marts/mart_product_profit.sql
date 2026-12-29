-- Profit per product per month, after product cost, refunds, shipping and a fair share of ad spend.
-- Allocation rules (documented in _marts.yml): each order's net shipping cost is shared across its lines by
-- revenue; each month's ad spend is shared across products by their revenue from paid channels (meta, google).
with lines as (
    select
        date_trunc('month', order_date)                         as month,
        order_sk,
        product_sk,
        channel,
        quantity,
        line_net_revenue,
        line_cogs,
        line_refund_amount
    from {{ ref('fct_order_items') }}
    where status = 'completed'
),

order_shipping as (
    select order_sk, shipping_cost - shipping_charged as net_shipping_cost
    from {{ ref('fct_orders') }}
    where status = 'completed'
),

lines_with_shipping as (
    select
        lines.*,
        order_shipping.net_shipping_cost * lines.line_net_revenue
            / nullif(sum(lines.line_net_revenue) over (partition by lines.order_sk), 0) as line_shipping_cost
    from lines
    inner join order_shipping using (order_sk)
),

product_month as (
    select
        month,
        product_sk,
        sum(quantity)                                                       as units_sold,
        sum(line_net_revenue)                                               as net_revenue,
        sum(line_net_revenue) filter (where channel in ('meta', 'google'))  as paid_net_revenue,
        sum(line_cogs)                                                      as cogs,
        sum(line_refund_amount)                                             as refunds,
        sum(line_shipping_cost)                                             as shipping_cost
    from lines_with_shipping
    group by 1, 2
),

monthly_ad_spend as (
    select date_trunc('month', spend_date) as month, sum(spend) as ad_spend
    from {{ ref('fct_ad_spend_daily') }}
    group by 1
),

allocated as (
    select
        product_month.*,
        monthly_ad_spend.ad_spend * coalesce(product_month.paid_net_revenue, 0)
            / nullif(sum(coalesce(product_month.paid_net_revenue, 0)) over (partition by product_month.month), 0)
                                                                            as allocated_ad_spend
    from product_month
    left join monthly_ad_spend using (month)
)

select
    {{ sk(['allocated.month', 'allocated.product_sk']) }}                   as product_month_sk,
    cast(allocated.month as date)                                           as month,
    allocated.product_sk,
    products.product_name,
    products.category,
    allocated.units_sold,
    allocated.net_revenue,
    allocated.cogs,
    allocated.refunds,
    allocated.shipping_cost,
    coalesce(allocated.allocated_ad_spend, 0)                               as allocated_ad_spend,
    allocated.net_revenue - allocated.cogs - allocated.refunds - allocated.shipping_cost
        - coalesce(allocated.allocated_ad_spend, 0)                         as net_profit,
    (allocated.net_revenue - allocated.cogs - allocated.refunds - allocated.shipping_cost
        - coalesce(allocated.allocated_ad_spend, 0)) / nullif(allocated.net_revenue, 0)   as net_margin
from allocated
inner join {{ ref('dim_products') }} as products using (product_sk)
