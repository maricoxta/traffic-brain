-- 005: n8n pode LER os marts do dbt (recomendações do dia), e só isso.
--
-- O dbt recria as tabelas a cada execução (drop + create), o que apaga GRANTs dados
-- tabela a tabela. Por isso usamos DEFAULT PRIVILEGES: toda tabela/view que o usuário
-- do dbt criar no schema marts já nasce legível pelo n8n_app.
--
-- Ajuste "postgres" se o dbt rodar com outro usuário no Supabase.
-- Depende da 002 (cria o papel n8n_app).

create schema if not exists marts;

grant usage on schema marts to n8n_app;
grant select on all tables in schema marts to n8n_app;

alter default privileges for role postgres in schema marts
    grant select on tables to n8n_app;
