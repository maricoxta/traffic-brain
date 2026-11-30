-- 004: Regra de formato para stop_reason.
--
-- Aceita qualquer palavra em minúsculas com sublinhado (end_turn, max_tokens, refusal, e motivos
-- que a API venha a criar), ou vazio. Recusa números e lixo: durante os testes, um parâmetro
-- trocado gravou "3647" (o total de tokens) nesta coluna sem nenhum erro.
-- Rodar antes: update ops.briefings set stop_reason = null where stop_reason ~ '^[0-9]+$';

alter table ops.briefings drop constraint if exists briefings_stop_reason_formato;
alter table ops.briefings add constraint briefings_stop_reason_formato
    check (stop_reason is null or stop_reason ~ '^[a-z][a-z_]*$');
