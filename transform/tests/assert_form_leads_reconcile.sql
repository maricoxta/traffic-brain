-- Reconciliação: leads de formulário contados nos insights vs. leads individuais da API de leads.
-- Na conta real pequenas diferenças são normais (leads de teste, orgânicos, atrasos), por isso só avisa.
-- Ignora os 2 dias mais antigos da janela: leads só são lidos a partir da data de início da carga.
{{ config(severity='warn') }}
with insights as (
    select ad_id, date_day, leads_form
    from {{ ref('fct_ad_performance_daily') }}
    where lead_channel = 'formulario'
),
leads as (
    select ad_id, created_date as date_day, count(*) as n_leads
    from {{ ref('fct_leads') }}
    where not is_organic
    group by 1, 2
)
select coalesce(i.ad_id, l.ad_id) as ad_id, coalesce(i.date_day, l.date_day) as date_day,
       i.leads_form, l.n_leads
from insights i
full outer join leads l on l.ad_id = i.ad_id and l.date_day = i.date_day
where coalesce(i.leads_form, 0) <> coalesce(l.n_leads, 0)
  and coalesce(i.date_day, l.date_day) > (select min(date_day) + 1 from insights)
