{# Números no formato brasileiro para textos de recomendação. #}
{% macro brl(valor) -%}
    replace(to_char(round(({{ valor }})::numeric), 'FM999,999,999,990'), ',', '.')
{%- endmacro %}

{% macro dec_br(valor, casas=1) -%}
    replace(round(({{ valor }})::numeric, {{ casas }})::text, '.', ',')
{%- endmacro %}
