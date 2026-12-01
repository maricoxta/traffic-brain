-- O total de leads deve ser a soma de formulário + landing page.
select *
from {{ ref('fct_ad_performance_daily') }}
where leads_total <> leads_form + leads_landing_page
