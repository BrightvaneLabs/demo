-- Every order's gross revenue equals the sum of its lines.
select orders.order_id, orders.gross_revenue, lines.line_total
from {{ ref('fct_orders') }} as orders
inner join (
    select order_sk, sum(line_revenue) as line_total
    from {{ ref('fct_order_items') }}
    group by 1
) as lines using (order_sk)
where abs(orders.gross_revenue - lines.line_total) > 0.01
