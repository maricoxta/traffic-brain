select
    id                                          as adset_id,
    campaign_id,
    name                                        as adset_name,
    status,
    effective_status,
    optimization_goal,
    billing_event,
    destination_type,
    case destination_type
        when 'ON_AD'   then 'formulario'
        when 'WEBSITE' then 'landing_page'
        else lower(destination_type)
    end                                         as lead_channel,
    (nullif(daily_budget, '')::numeric / 100)::numeric(14, 2)     as daily_budget_brl,
    (nullif(lifetime_budget, '')::numeric / 100)::numeric(14, 2)  as lifetime_budget_brl,
    created_time::timestamptz                   as created_at,
    updated_time::timestamptz                   as updated_at
from {{ source('meta', 'adsets') }}
