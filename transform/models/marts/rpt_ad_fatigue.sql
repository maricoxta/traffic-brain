-- Sinal de fadiga de criativo: CTR dos últimos 7 dias vs. CTR dos primeiros 7 dias de vida do anúncio.
-- Usa somas em janela (não média de taxas diárias).
with daily as (
    select
        ad_id,
        date_day,
        impressions,
        link_clicks,
        spend_brl,
        leads_total,
        frequency,
        row_number() over (partition by ad_id order by date_day) as day_of_life
    from {{ ref('fct_ad_performance_daily') }}
),

baseline as (
    select
        ad_id,
        {{ safe_divide('sum(link_clicks)', 'sum(impressions)') }} as ctr_first_7d
    from daily
    where day_of_life <= 7
    group by ad_id
    having count(*) = 7
),

rolling as (
    select
        ad_id,
        date_day,
        day_of_life,
        frequency,
        sum(link_clicks) over w   as link_clicks_7d,
        sum(impressions) over w   as impressions_7d,
        sum(spend_brl)   over w   as spend_7d,
        sum(leads_total) over w   as leads_7d
    from daily
    window w as (partition by ad_id order by date_day rows between 6 preceding and current row)
)

select
    r.ad_id,
    d.ad_name,
    d.campaign_name,
    r.date_day,
    r.day_of_life,
    r.frequency                                                   as frequency_day,
    {{ safe_divide('r.link_clicks_7d', 'r.impressions_7d') }}     as ctr_last_7d,
    b.ctr_first_7d,
    {{ safe_divide(safe_divide('r.link_clicks_7d', 'r.impressions_7d'), 'b.ctr_first_7d') }} as ctr_ratio_vs_launch,
    {{ safe_divide('r.spend_7d', 'r.leads_7d') }}                 as cpl_last_7d_brl,
    r.day_of_life > 7
      and {{ safe_divide(safe_divide('r.link_clicks_7d', 'r.impressions_7d'), 'b.ctr_first_7d') }}
          < {{ var('fatigue_ctr_ratio_threshold') }}              as is_fatigued
from rolling r
join baseline b using (ad_id)
join {{ ref('dim_ads') }} d using (ad_id)
