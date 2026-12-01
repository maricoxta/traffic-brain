select
    id                         as ad_id,
    adset_id,
    campaign_id,
    name                       as ad_name,
    status,
    effective_status,
    creative__id               as creative_id,
    created_time::timestamptz  as created_at,
    updated_time::timestamptz  as updated_at
from {{ source('meta', 'ads') }}
