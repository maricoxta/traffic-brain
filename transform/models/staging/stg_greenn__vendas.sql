select
    id                                   as venda_id,
    status,
    created_at::timestamptz              as pago_em,
    -- dia da venda no fuso da conta, para comparar com os dados diários da Meta
    (created_at::timestamptz at time zone '{{ var("account_timezone") }}')::date as data_venda,
    amount::numeric(14, 2)               as valor_brl,
    product__id                          as produto_id,
    product__name                        as produto,
    nullif(utm_source, '')               as utm_source,
    nullif(utm_content, '')              as utm_content,
    email_sha256,
    phone_sha256
from {{ source('greenn', 'vendas_greenn') }}
where status = 'paid'
