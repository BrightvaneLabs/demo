{#- Surrogate key: md5 of the business key columns, null-safe. -#}
{% macro sk(columns) -%}
    md5({%- for c in columns -%}coalesce(cast({{ c }} as varchar), '_null_'){%- if not loop.last %} || '|' || {% endif -%}{%- endfor -%})
{%- endmacro %}
