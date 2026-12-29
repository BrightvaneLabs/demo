{#- Data quality SLA: fails when the share of nulls in a required column reaches the threshold (default 2%). -#}
{% test null_rate_below(model, column_name, threshold=0.02) %}
select null_rate
from (
    select avg(case when {{ column_name }} is null then 1.0 else 0.0 end) as null_rate
    from {{ model }}
)
where null_rate >= {{ threshold }}
{% endtest %}
