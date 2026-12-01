select
    id                                          as campaign_id,
    account_id,
    name                                        as campaign_name,
    objective,
    status,
    effective_status,
    -- A Meta envia orçamentos em centavos, como texto.
    (nullif(daily_budget, '')::numeric / 100)::numeric(14, 2)     as daily_budget_brl,
    (nullif(lifetime_budget, '')::numeric / 100)::numeric(14, 2)  as lifetime_budget_brl,
    created_time::timestamptz                   as created_at,
    updated_time::timestamptz                   as updated_at
from {{ source('meta', 'campaigns') }}
