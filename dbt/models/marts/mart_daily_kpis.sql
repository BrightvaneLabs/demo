with orders as (
    select
        order_date,
        count(*)                                        as orders,
        count(distinct customer_sk)                     as customers,
        count(*) filter (where is_first_order)          as new_customers,
        sum(net_revenue)                                as net_revenue,
        sum(gross_profit)                               as gross_profit
    from {{ ref('fct_orders') }}
    where status = 'completed'
    group by 1
),

ads as (
    select spend_date, sum(spend) as ad_spend
    from {{ ref('fct_ad_spend_daily') }}
    group by 1
),

days as (
    select order_date as kpi_date from orders
    union
    select spend_date from ads
)

select
    days.kpi_date,
    coalesce(orders.orders, 0)                                          as orders,
    coalesce(orders.customers, 0)                                       as customers,
    coalesce(orders.new_customers, 0)                                   as new_customers,
    coalesce(orders.net_revenue, 0)                                     as net_revenue,
    coalesce(orders.gross_profit, 0)                                    as gross_profit,
    coalesce(ads.ad_spend, 0)                                           as ad_spend,
    coalesce(orders.gross_profit, 0) - coalesce(ads.ad_spend, 0)        as contribution_profit,
    orders.net_revenue / nullif(ads.ad_spend, 0)                        as revenue_per_ad_dollar,
    orders.net_revenue / nullif(orders.orders, 0)                       as average_order_value
from days
left join orders on orders.order_date = days.kpi_date
left join ads on ads.spend_date = days.kpi_date
