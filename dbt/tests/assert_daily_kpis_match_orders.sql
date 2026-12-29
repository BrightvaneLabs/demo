-- The daily KPI mart and the orders fact must agree on total completed revenue.
select kpis.total as kpi_total, orders.total as orders_total
from (select sum(net_revenue) as total from {{ ref('mart_daily_kpis') }}) as kpis
cross join (select sum(net_revenue) as total from {{ ref('fct_orders') }} where status = 'completed') as orders
where abs(kpis.total - orders.total) > 0.01
