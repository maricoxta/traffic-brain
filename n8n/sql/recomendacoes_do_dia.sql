-- Mensagem diária do perpétuo, pronta para o e-mail: devolve uma linha com assunto e corpo em HTML.
-- Lida pelo nó Postgres do fluxo "Recomendações do dia". Mesma lógica de scripts/recomendacoes_do_dia.py.
-- Só leitura: o usuário n8n_app tem apenas SELECT nos marts (migração 005).
with resumo as (
    select
        *,
        -- dados completos vão até ONTEM; se a referência for mais antiga, a carga das 6h falhou
        data_referencia < (now() at time zone 'America/Sao_Paulo')::date - 1 as desatualizado
    from marts.rpt_resumo_perpetuo
),
rec as (
    select
        r.*,
        min(prioridade) over (partition by ad_id) as prioridade_anuncio
    from marts.rpt_recomendacoes r
),
numerado as (
    select
        rec.*,
        dense_rank() over (order by prioridade_anuncio, gasto_14d desc, ad_id) as n
    from rec
),
-- Nomes vêm da conta de anúncios: escapar antes de colocar no HTML.
esc as (
    select
        n, ad_id, prioridade,
        replace(replace(replace(ad_name, '&', '&amp;'), '<', '&lt;'), '>', '&gt;') as ad_name,
        replace(replace(replace(campaign_name || ' › ' || adset_name, '&', '&amp;'), '<', '&lt;'), '>', '&gt;') as onde,
        case regra
            when 'pausar' then '⏸️'
            when 'lead_barato_sem_venda' then '⚠️'
            when 'trocar_criativo' then '🎨'
            when 'escalar' then '🚀'
            else '•'
        end as icone,
        recomendacao,
        justificativa
    from numerado
),
por_anuncio as (
    select
        n,
        format(
            '<p style="margin:16px 0 4px"><b>%s. %s</b><br><span style="color:#666">%s</span></p><ul style="margin:0">%s</ul>',
            n, min(ad_name), min(onde),
            string_agg(format('<li>%s <b>%s</b>: %s</li>', icone, recomendacao, justificativa), '' order by prioridade)
        ) as bloco,
        count(*) as qtd
    from esc
    group by n
),
corpo as (
    select
        coalesce(string_agg(bloco, '' order by n), '') as blocos,
        coalesce(sum(qtd), 0) as total_rec,
        count(*) as total_anuncios
    from por_anuncio
)
select
    to_char(resumo.data_referencia, 'DD/MM') as data_ref,
    corpo.total_rec,
    resumo.desatualizado,
    case when resumo.desatualizado then '⚠️ Dados desatualizados · ' else '' end
    || format(
        'Perpétuo · %s recomendação(ões) para %s',
        corpo.total_rec, to_char(resumo.data_referencia, 'DD/MM')
    ) as assunto,
    format(
        '<div style="font-family:Arial,sans-serif;font-size:14px;line-height:1.5;color:#222;max-width:640px">'
        '<h2 style="margin:0 0 12px">Perpétuo · recomendações de %s</h2>%s'
        '<p style="margin:0"><b>Últimos 14 dias</b></p><ul style="margin:4px 0 12px">'
        '<li>Investimento: R$ %s</li>'
        '<li>Vendas de anúncios: %s (custo por venda R$ %s; média de 28 dias R$ %s)</li>'
        '<li>Vendas orgânicas: %s (não entram na conta dos anúncios)</li></ul>'
        '%s'
        '<p style="margin-top:20px;color:#666">Nada foi alterado nas campanhas: são apenas recomendações. '
        'Responda este e-mail com o número do anúncio e <b>sim</b> ou <b>não</b> (e o motivo, se quiser).</p></div>',
        to_char(resumo.data_referencia, 'DD/MM'),
        case when resumo.desatualizado then
            '<p style="background:#fff3cd;padding:8px 12px;border-radius:4px">⚠️ <b>Atenção:</b> '
            'a carga de dados de hoje não rodou. Estes números são do último dia carregado; '
            'não aplique as recomendações antes de conferir.</p>'
        else '' end,
        replace(to_char(round(resumo.gasto_14d), 'FM999,999,990'), ',', '.'),
        resumo.vendas_anuncio_14d,
        replace(to_char(round(resumo.custo_por_venda_14d), 'FM999,999,990'), ',', '.'),
        replace(to_char(round(resumo.meta_custo_por_venda), 'FM999,999,990'), ',', '.'),
        resumo.vendas_organicas_14d,
        case
            when corpo.total_rec = 0
                then '<p>Nenhuma recomendação hoje: todos os anúncios ativos estão dentro das regras. ✅</p>'
            else format('<p style="margin:0"><b>%s recomendação(ões) para %s anúncio(s)</b></p>%s',
                        corpo.total_rec, corpo.total_anuncios, corpo.blocos)
        end
    ) as html
from resumo
cross join corpo;
