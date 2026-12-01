-- 002: Usuário dedicado ao n8n, com o menor privilégio possível.
--
-- O n8n só pode LER e INSERIR na memória de decisões. Sem UPDATE e sem DELETE:
-- o princípio append-only passa a ser garantido pelo banco, não só pelos fluxos.
--
-- A senha NÃO fica neste arquivo. Depois de aplicar, defina-a uma única vez no SQL Editor:
--     alter role n8n_app with password '<senha gerada no gerenciador de senhas>';

do $$
begin
    if not exists (select 1 from pg_roles where rolname = 'n8n_app') then
        create role n8n_app with login;
    end if;
end
$$;

grant usage on schema ops to n8n_app;
grant select, insert on ops.lancamentos, ops.briefings, ops.decisoes to n8n_app;
grant select on ops.v_lancamentos_status to n8n_app;

-- As tabelas têm RLS ligado (migração 001), então o acesso precisa de políticas explícitas.
drop policy if exists n8n_app_select on ops.lancamentos;
drop policy if exists n8n_app_insert on ops.lancamentos;
drop policy if exists n8n_app_select on ops.briefings;
drop policy if exists n8n_app_insert on ops.briefings;
drop policy if exists n8n_app_select on ops.decisoes;
drop policy if exists n8n_app_insert on ops.decisoes;

create policy n8n_app_select on ops.lancamentos for select to n8n_app using (true);
create policy n8n_app_insert on ops.lancamentos for insert to n8n_app with check (true);
create policy n8n_app_select on ops.briefings   for select to n8n_app using (true);
create policy n8n_app_insert on ops.briefings   for insert to n8n_app with check (true);
create policy n8n_app_select on ops.decisoes    for select to n8n_app using (true);
create policy n8n_app_insert on ops.decisoes    for insert to n8n_app with check (true);
