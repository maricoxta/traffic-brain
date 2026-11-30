select
    id                                  as lead_id,
    ad_id,
    adset_id,
    campaign_id,
    form_id,
    created_time::timestamptz           as created_at,
    -- created_time vem em UTC; convertemos para o dia no fuso da conta para bater com os insights.
    (created_time::timestamptz at time zone '{{ var("account_timezone") }}')::date as created_date,
    platform,
    is_organic,
    email_sha256,
    phone_sha256,
    field_interesse                     as interest
from {{ source('meta', 'leads') }}
