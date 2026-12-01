-- Liga cada venda ao anúncio que a gerou, em ordem de confiança:
--   1. UTM do link (utm_content = id do anúncio): vendas que vieram de landing page
--   2. Lead de formulário com o mesmo e-mail ou telefone (hash), cadastrado até 30 dias antes
--      da compra; havendo vários, vale o lead mais recente (último toque)
--   3. Nenhum dos dois: venda orgânica (perfil, stories, lives). NÃO conta para os anúncios.
with vendas as (
    select * from {{ ref('stg_greenn__vendas') }}
),

por_lead as (
    select distinct on (v.venda_id)
        v.venda_id,
        l.ad_id,
        l.lead_id
    from vendas v
    join {{ ref('stg_meta__leads') }} l
      on (l.email_sha256 = v.email_sha256 or l.phone_sha256 = v.phone_sha256)
     and l.created_at <= v.pago_em
     and l.created_at >= v.pago_em - interval '30 days'
    where v.utm_content is null
    order by v.venda_id, l.created_at desc
)

select
    v.venda_id,
    v.pago_em,
    v.data_venda,
    v.valor_brl,
    v.produto,
    coalesce(v.utm_content, pl.ad_id)                as ad_id,
    pl.lead_id,
    case
        when v.utm_content is not null then 'utm'
        when pl.ad_id is not null then 'lead_formulario'
        else 'organico'
    end                                              as metodo_atribuicao
from vendas v
left join por_lead pl using (venda_id)
