-- Product profit must account for all completed revenue and all ad spend (allocation loses nothing).
select *
from (
    select
        (select sum(net_revenue) from {{ ref('mart_product_profit') }})                            as product_revenue,
        (select sum(net_revenue) from {{ ref('fct_orders') }} where status = 'completed')          as order_revenue,
        (select sum(allocated_ad_spend) from {{ ref('mart_product_profit') }})                     as allocated_spend,
        (select sum(spend) from {{ ref('fct_ad_spend_daily') }})                                   as total_spend
)
where abs(product_revenue - order_revenue) > 0.01
   or abs(allocated_spend - total_spend) > 0.01
