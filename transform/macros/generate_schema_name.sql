{# Usa o nome do schema exatamente como configurado (staging, marts...),
   em vez do padrão do dbt que concatena com o schema do target.
   A var schema_suffix separa ambientes no mesmo banco, ex.: --vars '{schema_suffix: _sandbox}'. #}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- if custom_schema_name is none -%}{{ target.schema }}{%- else -%}{{ custom_schema_name | trim }}{{ var('schema_suffix', '') }}{%- endif -%}
{%- endmacro %}
