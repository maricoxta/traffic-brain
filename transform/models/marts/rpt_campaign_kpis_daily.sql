-- KPIs de leads por campanha e dia, calculados a partir das somas.
-- Frequência fica de fora: alcance não é somável entre anúncios (mesma pessoa em vários).
-- Para frequência de campanha é preciso pedir à Meta o alcance já agregado.
select
    f.date_day,
    f.campaign_id,
    d.campaign_name,
    sum(f.spend_brl)                                                      as spend_brl,
    sum(f.impressions)                                                    as impressions,
    sum(f.link_clicks)                                                    as link_clicks,
    sum(f.leads_total)                                                    as leads_total,
    {{ safe_divide('sum(f.spend_brl)', 'sum(f.leads_total)') }}           as cpl_brl,
    {{ safe_divide('sum(f.link_clicks)', 'sum(f.impressions)') }}         as link_ctr,
    {{ safe_divide('sum(f.spend_brl) * 1000', 'sum(f.impressions)') }}    as cpm_brl,
    {{ safe_divide('sum(f.leads_total)', 'sum(f.link_clicks)') }}         as click_to_lead_rate
from {{ ref('fct_ad_performance_daily') }} f
join (select distinct campaign_id, campaign_name from {{ ref('dim_ads') }}) d using (campaign_id)
group by 1, 2, 3
