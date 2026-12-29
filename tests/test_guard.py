import pytest

from halden.assistant.guard import UnsafeSQL, check_sql, tables_used

ALLOWED = {"fct_orders", "mart_daily_kpis", "mart_product_profit"}


@pytest.mark.parametrize("sql", [
    "select sum(net_revenue) from prod.mart_daily_kpis",
    "select * from mart_daily_kpis where kpi_date = date '2026-11-27'",
    "with p as (select product_name, sum(net_profit) as profit from prod.mart_product_profit group by 1) "
    "select * from p order by profit limit 3",
    "select channel from prod.fct_orders union select 'meta'",
])
def test_allows_read_only_queries_on_allowed_tables(sql):
    assert "limit" in check_sql(sql, ALLOWED).lower()


@pytest.mark.parametrize("sql, reason", [
    ("delete from prod.fct_orders", "only SELECT"),
    ("drop table prod.fct_orders", "only SELECT"),
    ("insert into prod.fct_orders values (1)", "only SELECT"),
    ("update prod.fct_orders set status = 'x'", "only SELECT"),
    ("select 1; select 2", "exactly one statement"),
    ("select * from read_csv('/etc/passwd')", "read_csv"),
    ("select * from prod.fct_orders where order_id in (select * from read_parquet('x'))", "read_parquet"),
    ("select * from raw.orders", "prod schema"),
    ("select * from prod.dim_customers", "allow-list"),
    ("attach 'other.duckdb'", "only SELECT"),
    ("copy prod.fct_orders to 'leak.csv'", "only SELECT"),
    ("selec frm", "parse|only SELECT"),
])
def test_blocks_unsafe_queries(sql, reason):
    with pytest.raises(UnsafeSQL, match=reason):
        check_sql(sql, ALLOWED)


def test_respects_existing_limit_and_caps_unbounded_queries():
    assert check_sql("select * from prod.fct_orders limit 5", ALLOWED).lower().endswith("limit 5")
    assert check_sql("select * from prod.fct_orders", ALLOWED, max_rows=50).lower().endswith("limit 50")


def test_tables_used_ignores_ctes():
    sql = "with x as (select * from prod.fct_orders) select * from x join prod.mart_daily_kpis on true"
    assert tables_used(sql) == ["fct_orders", "mart_daily_kpis"]
