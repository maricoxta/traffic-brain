select
    a.ad_id,
    a.ad_name,
    a.status                as ad_status,
    a.creative_id,
    a.created_at            as ad_created_at,
    s.adset_id,
    s.adset_name,
    s.lead_channel,
    s.optimization_goal,
    s.daily_budget_brl      as adset_daily_budget_brl,
    c.campaign_id,
    c.campaign_name,
    c.objective,
    c.daily_budget_brl      as campaign_daily_budget_brl,
    -- Onde mora o orçamento define o que o agente poderá alterar (Fase 4).
    case when c.daily_budget_brl is not null or c.lifetime_budget_brl is not null
         then 'campaign' else 'adset' end as budget_level
from {{ ref('stg_meta__ads') }} a
join {{ ref('stg_meta__adsets') }} s using (adset_id)
join {{ ref('stg_meta__campaigns') }} c on c.campaign_id = s.campaign_id
