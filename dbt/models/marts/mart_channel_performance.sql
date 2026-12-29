with orders as (
    select
        date_trunc('month', order_date)             as month,
        channel,
        count(*)                                    as orders,
        count(*) filter (where is_first_order)      as new_customers,
        sum(net_revenue)                            as net_revenue,
        sum(gross_profit)                           as gross_profit
    from {{ ref('fct_orders') }}
    where status = 'completed'
    group by 1, 2
),

spend as (
    select date_trunc('month', spend_date) as month, channel, sum(spend) as ad_spend
    from {{ ref('fct_ad_spend_daily') }}
    group by 1, 2
)

select
    {{ sk(['orders.month', 'orders.channel']) }}                        as channel_month_sk,
    cast(orders.month as date)                                          as month,
    orders.channel,
    orders.channel in ('meta', 'google')                                as is_paid_channel,
    orders.orders,
    orders.new_customers,
    orders.net_revenue,
    orders.gross_profit,
    coalesce(spend.ad_spend, 0)                                         as ad_spend,
    orders.gross_profit - coalesce(spend.ad_spend, 0)                   as profit_after_ads,
    orders.net_revenue / nullif(spend.ad_spend, 0)                      as revenue_per_ad_dollar,
    (orders.gross_profit - spend.ad_spend) / nullif(spend.ad_spend, 0)  as profit_per_ad_dollar,
    spend.ad_spend / nullif(orders.new_customers, 0)                    as cost_per_new_customer
from orders
left join spend using (month, channel)
