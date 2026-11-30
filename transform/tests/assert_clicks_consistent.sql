-- Cliques no link não podem exceder cliques totais, nem cliques totais exceder impressões.
select *
from {{ ref('fct_ad_performance_daily') }}
where link_clicks > clicks_all or clicks_all > impressions
