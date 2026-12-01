select
    _dlt_id                             as insight_row_id,
    account_id,
    campaign_id,
    adset_id,
    ad_id,
    date_start::date                    as date_day,
    spend::numeric(14, 2)               as spend_brl,
    impressions::bigint                 as impressions,
    -- reach NÃO é somável entre dias ou anúncios (a mesma pessoa conta várias vezes).
    reach::bigint                       as reach,
    frequency::numeric                  as frequency,
    clicks::bigint                      as clicks_all,
    inline_link_clicks::bigint          as link_clicks
from {{ source('meta', 'insights') }}
