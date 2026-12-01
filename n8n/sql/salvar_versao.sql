-- Nó "Salvar versão" (Postgres → Execute a SQL query), credencial n8n_app.
-- Grava uma nova versão do briefing após um pedido de ajuste. O número da versão vem do banco
-- (maior versão do lançamento + 1); a regra unique (lancamento_id, versao) impede duplicatas.
-- Devolve o mesmo formato do "Salvar briefing", para as duas rotas seguirem pelo mesmo caminho.
-- Parâmetros: $1 lancamento_id | $2 briefing em Markdown | $3 modelo
--             $4 tokens de entrada | $5 tokens de saída | $6 id da execução do n8n | $7 stop_reason
insert into ops.briefings (lancamento_id, versao, conteudo_md, modelo, prompt_versao, tokens_entrada, tokens_saida, n8n_execution_id, stop_reason)
select $1::uuid, coalesce(max(versao), 0) + 1, $2, $3, 'briefing-ajuste-v1', nullif($4, '')::int, nullif($5, '')::int, $6, nullif($7, '')
from ops.briefings
where lancamento_id = $1::uuid
returning id as briefing_id, lancamento_id, versao, conteudo_md;
