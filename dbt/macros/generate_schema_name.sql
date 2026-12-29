{#- Layers map straight to schemas: raw (ingest) -> clean (staging) -> prod (marts). -#}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {{ custom_schema_name | trim if custom_schema_name else target.schema }}
{%- endmacro %}
