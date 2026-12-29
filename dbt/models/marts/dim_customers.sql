with customers as (
    select * from {{ ref('stg_store__customers') }}
),

completed as (
    select
        customer_sk,
        count(*)                as lifetime_orders,
        min(ordered_at)         as first_order_at,
        max(ordered_at)         as last_order_at,
        sum(net_revenue)        as lifetime_net_revenue
    from {{ ref('fct_orders') }}
    where status = 'completed'
    group by 1
)

select
    {{ sk(['customers.customer_hash']) }}                   as customer_sk,
    customers.customer_hash,
    customers.signed_up_at,
    customers.country_code,
    customers.acquisition_channel,
    completed.first_order_at,
    completed.last_order_at,
    coalesce(completed.lifetime_orders, 0)                  as lifetime_orders,
    coalesce(completed.lifetime_net_revenue, 0)             as lifetime_net_revenue,
    coalesce(completed.lifetime_orders, 0) > 1              as is_repeat_customer
from customers
left join completed
    on completed.customer_sk = {{ sk(['customers.customer_hash']) }}
