{#- Use the custom schema name exactly (staging / intermediate / marts / simulation) instead of
    dbt's default "<target schema>_<custom schema>" so schemas match the Phase 1 design. -#}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- if custom_schema_name is none -%}{{ target.schema }}{%- else -%}{{ custom_schema_name | trim }}{%- endif -%}
{%- endmacro %}
