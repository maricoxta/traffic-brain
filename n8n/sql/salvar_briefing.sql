-- Nó "Salvar briefing" (Postgres → Execute a SQL query), credencial n8n_app.
-- Parâmetros ($1..$11), passados em Options → Query Parameters (nunca concatenar texto no SQL):
--  $1 nome | $2 produto | $3 público-alvo | $4 oferta | $5 período | $6 observações
--  $7 id da execução do n8n | $8 briefing em Markdown | $9 modelo | $10 tokens de entrada | $11 tokens de saída
--  $12 stop_reason (motivo de parada do modelo)
with l as (
  insert into ops.lancamentos (nome, produto, publico_alvo, oferta, periodo, observacoes, n8n_execution_id)
  values ($1, $2, $3, $4, $5, $6, $7)
  returning id
)
insert into ops.briefings (lancamento_id, versao, conteudo_md, modelo, prompt_versao, tokens_entrada, tokens_saida, n8n_execution_id, stop_reason)
select id, 1, $8, $9, 'briefing-v1', nullif($10, '')::int, nullif($11, '')::int, $7, nullif($12, '')
from l
returning id as briefing_id, lancamento_id, versao, conteudo_md;
