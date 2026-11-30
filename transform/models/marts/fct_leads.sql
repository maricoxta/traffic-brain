-- Grão: um lead de formulário instantâneo.
-- Pronto para a Fase 2: o CRM será cruzado por lead_id ou pelos hashes de email/telefone.
select
    l.lead_id,
    l.created_at,
    l.created_date,
    l.ad_id,
    l.adset_id,
    l.campaign_id,
    l.form_id,
    l.platform,
    l.is_organic,
    l.interest,
    l.email_sha256,
    l.phone_sha256
from {{ ref('stg_meta__leads') }} l
