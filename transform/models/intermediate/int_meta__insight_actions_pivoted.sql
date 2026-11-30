-- Uma linha por linha de insights, com as conversões em colunas.
-- action_type relevantes para leads:
--   lead                              = total de leads (formulário + pixel)
--   onsite_conversion.lead_grouped    = leads de formulário instantâneo
--   offsite_conversion.fb_pixel_lead  = leads de landing page (via pixel)
select
    insight_row_id,
    coalesce(sum(action_value) filter (where action_type = 'lead'), 0)                             as leads_total,
    coalesce(sum(action_value) filter (where action_type = 'onsite_conversion.lead_grouped'), 0)   as leads_form,
    coalesce(sum(action_value) filter (where action_type = 'offsite_conversion.fb_pixel_lead'), 0) as leads_landing_page,
    coalesce(sum(action_value) filter (where action_type = 'landing_page_view'), 0)                as landing_page_views
from {{ ref('stg_meta__insight_actions') }}
group by insight_row_id
