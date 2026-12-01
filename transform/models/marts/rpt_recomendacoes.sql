-- O "cérebro" em sua forma mais simples: regras explícitas sobre os anúncios ativos.
-- Os limites ficam em dbt_project.yml (vars "regras_*"): são as regras do dono, editáveis.
-- Cada recomendação traz a justificativa com os números que a dispararam.
-- Janela de 14 dias para as regras de venda: com poucas vendas por anúncio, 7 dias é ruído.
{% set r = var('regras') %}

with ref as (
    select data_referencia as d, meta_custo_por_venda as meta_cpv, meta_custo_por_lead as meta_cpl
    from {{ ref('rpt_resumo_perpetuo') }}
),

desempenho as (
    select
        f.ad_id,
        sum(f.spend_brl)   filter (where f.date_day > ref.d - 14) as gasto_14d,
        sum(f.leads_total) filter (where f.date_day > ref.d - 14) as leads_14d,
        sum(f.spend_brl)   filter (where f.date_day = ref.d)      as gasto_dia
    from {{ ref('fct_ad_performance_daily') }} f cross join ref
    group by f.ad_id
),

vendas as (
    select
        v.ad_id,
        count(*)         filter (where v.data_venda > ref.d - 14) as vendas_14d,
        sum(v.valor_brl) filter (where v.data_venda > ref.d - 14) as receita_14d
    from {{ ref('fct_vendas') }} v cross join ref
    where v.origem = 'anuncio' and v.data_venda <= ref.d
    group by v.ad_id
),

base as (
    select
        ref.d                                                            as data_referencia,
        d.ad_id,
        a.ad_name,
        a.campaign_name,
        a.adset_name,
        d.gasto_14d,
        d.leads_14d,
        coalesce(v.vendas_14d, 0)                                        as vendas_14d,
        coalesce(v.receita_14d, 0)                                       as receita_14d,
        {{ safe_divide('d.gasto_14d', 'v.vendas_14d') }}                 as cpv_14d,
        {{ safe_divide('d.gasto_14d', 'd.leads_14d') }}                  as cpl_14d,
        ref.meta_cpv,
        ref.meta_cpl,
        fa.ctr_ratio_vs_launch,
        coalesce(fa.is_fatigued, false)                                  as fadiga
    from desempenho d
    cross join ref
    join {{ ref('dim_ads') }} a using (ad_id)
    left join vendas v using (ad_id)
    left join {{ ref('rpt_ad_fatigue') }} fa on fa.ad_id = d.ad_id and fa.date_day = ref.d
    where d.gasto_dia > 0                      -- só anúncios que estão rodando
),

regras as (
    -- 1. Pausar: gastou bastante sem vender, ou vende caro demais
    select *, 'pausar' as regra, 1 as prioridade,
           'Pausar o anúncio' as recomendacao,
           case when vendas_14d = 0
                then format('Gastou R$ %s em 14 dias, gerou %s leads e nenhuma venda (%sx o custo por venda médio da conta, R$ %s).',
                            {{ brl('gasto_14d') }}, leads_14d, {{ dec_br('gasto_14d / meta_cpv') }}, {{ brl('meta_cpv') }})
                else format('Custo por venda de R$ %s em 14 dias, %sx a média da conta (R$ %s).',
                            {{ brl('cpv_14d') }}, {{ dec_br('cpv_14d / meta_cpv') }}, {{ brl('meta_cpv') }})
           end as justificativa
    from base
    where (vendas_14d = 0 and gasto_14d >= {{ r.pausar_gasto_sem_venda_multiplo }} * meta_cpv)
       or (vendas_14d > 0 and cpv_14d >= {{ r.pausar_cpv_multiplo }} * meta_cpv
           and gasto_14d >= {{ r.pausar_gasto_sem_venda_multiplo }} * meta_cpv)

    union all
    -- 2. Lead barato que não vende: a armadilha que só o cruzamento com vendas mostra
    select *, 'lead_barato_sem_venda', 2,
           'Revisar: leads baratos que não viram venda',
           format('Custo por lead de R$ %s (%s%% abaixo da média), mas %s venda(s) em %s leads nos últimos 14 dias.',
                  {{ dec_br('cpl_14d', 2) }}, round((1 - cpl_14d / meta_cpl) * 100), vendas_14d, leads_14d)
    from base
    where leads_14d >= {{ r.isca_leads_minimos }}
      and cpl_14d <= {{ r.isca_cpl_multiplo }} * meta_cpl
      and (vendas_14d = 0 or cpv_14d > meta_cpv)

    union all
    -- 3. Trocar criativo: o interesse caiu desde o lançamento do anúncio
    select *, 'trocar_criativo', 3,
           'Trocar o criativo',
           format('A taxa de cliques dos últimos 7 dias está em %s%% da taxa da primeira semana do anúncio.',
                  round(ctr_ratio_vs_launch * 100))
    from base
    where fadiga

    union all
    -- 4. Escalar: vende barato com volume mínimo
    select *, 'escalar', 4,
           format('Aumentar a verba em até %s%%', {{ r.escalar_aumento_pct }}),
           format('%s vendas em 14 dias a R$ %s cada, %s%% abaixo da média da conta (R$ %s).',
                  vendas_14d, {{ brl('cpv_14d') }}, round((1 - cpv_14d / meta_cpv) * 100), {{ brl('meta_cpv') }})
    from base
    where vendas_14d >= {{ r.escalar_vendas_minimas }}
      and cpv_14d <= {{ r.escalar_cpv_multiplo }} * meta_cpv
      and not fadiga
)

select
    data_referencia, prioridade, regra, recomendacao, justificativa,
    ad_id, ad_name, adset_name, campaign_name,
    round(gasto_14d, 2) as gasto_14d, leads_14d, vendas_14d, round(receita_14d, 2) as receita_14d,
    round(cpv_14d, 2) as cpv_14d, round(meta_cpv, 2) as meta_cpv
from regras
