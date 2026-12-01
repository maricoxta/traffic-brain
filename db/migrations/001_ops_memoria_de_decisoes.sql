-- 001: Memória de decisões dos fluxos de IA (briefings de lançamento).
--
-- Princípios:
-- - Append-only: nada é sobrescrito. Cada versão de briefing e cada decisão viram uma linha nova.
-- - O briefing é gravado ANTES da decisão, para que um briefing sem resposta também fique registrado.
-- - Schema "ops" (operacional), fora do "public" que o Supabase expõe nas APIs.

create schema if not exists ops;

create table if not exists ops.lancamentos (
    id                uuid primary key default gen_random_uuid(),
    nome              text not null,
    produto           text,
    publico_alvo      text,
    oferta            text,
    periodo           text,
    observacoes       text,
    n8n_execution_id  text,
    criado_em         timestamptz not null default now()
);

create table if not exists ops.briefings (
    id                uuid primary key default gen_random_uuid(),
    lancamento_id     uuid not null references ops.lancamentos (id),
    versao            int  not null default 1 check (versao >= 1),
    conteudo_md       text not null,
    modelo            text not null,           -- ex.: claude-sonnet-5-5
    prompt_versao     text not null,           -- ex.: briefing-v1 (permite comparar prompts)
    tokens_entrada    int,
    tokens_saida      int,
    n8n_execution_id  text,
    gerado_em         timestamptz not null default now(),
    unique (lancamento_id, versao)
);

create table if not exists ops.decisoes (
    id                uuid primary key default gen_random_uuid(),
    briefing_id       uuid not null references ops.briefings (id),
    decisao           text not null check (decisao in ('aprovado', 'ajustar', 'sem_resposta')),
    comentarios       text,
    decidido_por      text,                    -- preenchido quando o formulário tiver autenticação
    decidido_em       timestamptz not null default now()
);

create index if not exists idx_briefings_lancamento on ops.briefings (lancamento_id);
create index if not exists idx_decisoes_briefing on ops.decisoes (briefing_id);

-- Visão de leitura: o estado mais recente de cada lançamento.
create or replace view ops.v_lancamentos_status as
select
    l.id            as lancamento_id,
    l.nome,
    b.versao        as ultima_versao,
    b.modelo,
    b.prompt_versao,
    coalesce(d.decisao, 'pendente') as status,
    d.comentarios,
    b.gerado_em,
    d.decidido_em
from ops.lancamentos l
join lateral (
    select * from ops.briefings b where b.lancamento_id = l.id order by b.versao desc limit 1
) b on true
left join lateral (
    select * from ops.decisoes d where d.briefing_id = b.id order by d.decidido_em desc limit 1
) d on true;

-- Defesa extra: liga RLS. Sem políticas, nenhuma API pública lê ou escreve estas tabelas;
-- a pipeline e o n8n acessam com o usuário do banco (dono das tabelas), que não é afetado.
alter table ops.lancamentos enable row level security;
alter table ops.briefings   enable row level security;
alter table ops.decisoes    enable row level security;
