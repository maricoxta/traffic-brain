-- Grão: uma venda paga. origem separa o que veio de anúncio do que veio do orgânico.
select
    a.venda_id,
    a.pago_em,
    a.data_venda,
    a.valor_brl,
    a.produto,
    case when a.metodo_atribuicao = 'organico' then 'organico' else 'anuncio' end as origem,
    a.metodo_atribuicao,
    a.ad_id,
    d.adset_id,
    d.campaign_id,
    a.lead_id
from {{ ref('int_vendas_atribuidas') }} a
left join {{ ref('dim_ads') }} d using (ad_id)
