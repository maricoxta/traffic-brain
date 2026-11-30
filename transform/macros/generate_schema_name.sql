{# Usa o nome do schema exatamente como configurado (staging, marts...),
   em vez do padrão do dbt que concatena com o schema do target. #}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {%- if custom_schema_name is none -%}{{ target.schema }}{%- else -%}{{ custom_schema_name | trim }}{%- endif -%}
{%- endmacro %}
