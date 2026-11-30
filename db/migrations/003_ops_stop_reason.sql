-- 003: Guarda o motivo de parada do modelo em cada versão de briefing.
--
-- stop_reason vem da resposta da API do Claude:
--   end_turn   = o modelo terminou normalmente
--   max_tokens = a resposta foi CORTADA pelo limite de tokens
--   refusal    = o modelo recusou o pedido
-- Sem esta coluna, um corte só era percebido pelo número redondo em tokens_saida.
-- Coluna nova e opcional: as linhas antigas ficam com NULL (o histórico não é reescrito).
-- Sem check constraint de propósito: a API pode criar novos motivos no futuro.

alter table ops.briefings add column if not exists stop_reason text;
