-- Uma linha: a foto do perpétuo nos últimos 14 dias, com a meta de custo por venda
-- (média da conta nos últimos 28 dias) que as regras usam como régua.
with ref as (
    select max(date_day) as d from {{ ref('fct_ad_performance_daily') }}
),

gasto as (
    select
        sum(f.spend_brl)   filter (where f.date_day > ref.d - 14) as gasto_14d,
        sum(f.leads_total) filter (where f.date_day > ref.d - 14) as leads_14d,
        sum(f.spend_brl)   filter (where f.date_day > ref.d - 28) as gasto_28d,
        sum(f.leads_total) filter (where f.date_day > ref.d - 28) as leads_28d
    from {{ ref('fct_ad_performance_daily') }} f cross join ref
),

vendas as (
    select
        count(*)          filter (where v.origem = 'anuncio'  and v.data_venda > ref.d - 14) as vendas_anuncio_14d,
        count(*)          filter (where v.origem = 'organico' and v.data_venda > ref.d - 14) as vendas_organicas_14d,
        sum(v.valor_brl)  filter (where v.origem = 'anuncio'  and v.data_venda > ref.d - 14) as receita_anuncio_14d,
        count(*)          filter (where v.origem = 'anuncio'  and v.data_venda > ref.d - 28) as vendas_anuncio_28d
    from {{ ref('fct_vendas') }} v cross join ref
    where v.data_venda <= ref.d
)

select
    ref.d                                                                 as data_referencia,
    g.gasto_14d,
    g.leads_14d,
    v.vendas_anuncio_14d,
    v.vendas_organicas_14d,
    v.receita_anuncio_14d,
    {{ safe_divide('g.gasto_14d', 'v.vendas_anuncio_14d') }}             as custo_por_venda_14d,
    {{ safe_divide('v.receita_anuncio_14d', 'g.gasto_14d') }}            as roas_14d,
    {{ safe_divide('g.gasto_28d', 'v.vendas_anuncio_28d') }}             as meta_custo_por_venda,
    {{ safe_divide('g.gasto_28d', 'g.leads_28d') }}                      as meta_custo_por_lead
from ref cross join gasto g cross join vendas v
