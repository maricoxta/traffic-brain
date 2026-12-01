-- Grão: um anúncio por dia (fuso da conta).
-- Só métricas ADITIVAS. Taxas (CPL, CTR...) são calculadas nos relatórios a partir das
-- somas, nunca pela média das taxas diárias.
select
    i.ad_id || '|' || i.date_day           as ad_day_key,
    i.date_day,
    i.ad_id,
    i.adset_id,
    i.campaign_id,
    d.lead_channel,
    i.spend_brl,
    i.impressions,
    i.reach,          -- não somar entre dias/anúncios
    i.frequency,      -- idem
    i.clicks_all,
    i.link_clicks,
    coalesce(p.landing_page_views, 0)      as landing_page_views,
    coalesce(p.leads_total, 0)             as leads_total,
    coalesce(p.leads_form, 0)              as leads_form,
    coalesce(p.leads_landing_page, 0)      as leads_landing_page
from {{ ref('stg_meta__insights') }} i
left join {{ ref('int_meta__insight_actions_pivoted') }} p using (insight_row_id)
left join {{ ref('dim_ads') }} d using (ad_id)
