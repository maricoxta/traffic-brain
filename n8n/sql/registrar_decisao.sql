-- Nó "Registrar decisão" (Postgres → Execute a SQL query), credencial n8n_app.
-- Normaliza a decisão no banco: 'Aprovar ' → aprovado, 'Ajustar' → ajustar, vazio (timeout) → sem_resposta.
-- Parâmetros: $1 briefing_id | $2 decisão do formulário | $3 comentários
insert into ops.decisoes (briefing_id, decisao, comentarios)
values (
  $1::uuid,
  case lower(trim(coalesce($2, '')))
    when 'aprovar' then 'aprovado'
    when 'ajustar' then 'ajustar'
    else 'sem_resposta'
  end,
  nullif(trim(coalesce($3, '')), '')
)
returning id as decisao_id, decisao, comentarios;
