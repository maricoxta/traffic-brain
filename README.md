# traffic-brain

Cérebro de tráfego pago para uma conta de **geração de leads** na Meta (Facebook/Instagram Ads).

Objetivo final: um sistema que faz o trabalho operacional de um gestor de tráfego, ou seja,
monitorar, diagnosticar, recomendar e (com guardrails) agir. A autonomia cresce por fases:

| Fase | Entrega | Status |
|---|---|---|
| 1 | Ingestão somente leitura da Meta + modelagem + KPIs | ✅ com dados sintéticos |
| 2 | Cruzar leads com o CRM (custo por **venda**, não só por lead) | ⏳ |
| 3 | Agente que diagnostica e recomenda (sem executar) | ⏳ |
| 4 | Execução de ações com aprovação humana + log de auditoria | ⏳ |
| 5 | Autonomia limitada por guardrails | ⏳ |

## Arquitetura (Fase 1)

```
Meta Marketing API ──┐
                     ├─► dlt (Python) ─► Postgres: raw_meta ─► dbt ─► staging ─► marts
Fonte sintética  ────┘     merge idempotente                  snapshots (histórico SCD2)
       ▲
 DATA_SOURCE=synthetic | meta_api
```

- **Ingestão:** Python + [dlt](https://dlthub.com), em `ingestion/`
- **Banco:** Postgres (local em dev; Supabase em produção)
- **Transformação e testes:** dbt-core, em `transform/`
- **Orquestração:** GitHub Actions (`ci.yml` em todo push; `daily_load.yml` diário)

## Como rodar

```bash
cp .env.example .env            # ajuste as credenciais do Postgres
uv sync
uv run python -m ingestion.pipeline                   # carga (usa AS_OF_DATE ou hoje)
uv run --env-file .env dbt build --project-dir transform --profiles-dir transform
uv run pytest -q
```

Para simular a pipeline rodando em dias diferentes (e ver o reprocessamento):

```bash
uv run python -m ingestion.pipeline --as-of 2026-11-20
uv run python -m ingestion.pipeline --as-of 2026-11-23
```

## Modelos

| Modelo | Grão | Para quê |
|---|---|---|
| `marts.dim_ads` | anúncio | anúncio + conjunto + campanha, canal do lead, onde mora o orçamento |
| `marts.fct_ad_performance_daily` | anúncio × dia | só métricas aditivas (gasto, impressões, cliques, leads por canal) |
| `marts.fct_leads` | lead | leads de formulário, sem PII em texto puro, prontos para cruzar com o CRM |
| `marts.rpt_campaign_kpis_daily` | campanha × dia | CPL, CTR, CPM, taxa clique → lead |
| `marts.rpt_ad_fatigue` | anúncio × dia | CTR dos últimos 7 dias vs. lançamento; flag de fadiga |
| `snapshots.snap_meta__*` | versão da entidade | histórico de status e orçamento (base para auditar o agente) |

## Decisões de engenharia

**1. Reprocessamento de uma janela, não carga "só de ontem".**
A Meta continua atribuindo conversões a dias passados (janelas de atribuição de até 28 dias).
Cada execução recarrega os últimos `LOOKBACK_DAYS` e faz *merge* por `(ad_id, date_start)`:
valores revisados são sobrescritos e nada é duplicado. Se a pipeline ficar parada mais que a janela,
ela recomeça de onde parou. O estado (`last_until`) fica no próprio banco, então o runner do
GitHub Actions pode ser descartável.

**2. Fonte trocável por contrato.**
`ingestion/sources/base.py` define o contrato. A fonte sintética devolve exatamente o formato da
Graph API (números como string, orçamento em centavos, conversões na lista `actions`, campos vazios
omitidos). Trocar para a conta real é `DATA_SOURCE=meta_api`.

**3. Colunas declaradas explicitamente.**
A Meta omite campos sem valor. Sem declarar `daily_budget`, `lifetime_budget` etc. no dlt, a coluna
poderia não existir e quebrar o dbt.

**4. Privacidade desde a origem (LGPD).**
Nome, email e telefone dos leads **nunca** chegam ao banco em texto puro. Email e telefone são
normalizados e gravados como SHA-256; o CRM aplicará a mesma regra para permitir o cruzamento.
Outros campos do formulário só entram se estiverem em `LEAD_FIELDS_ALLOWLIST`.

**5. Fuso horário.**
Métricas diárias seguem o fuso da conta (`America/Sao_Paulo`), mas `created_time` dos leads vem em
UTC. `stg_meta__leads.created_date` converte para o fuso da conta; sem isso, leads da noite caem
no dia seguinte e a reconciliação falha.

**6. Taxas são calculadas a partir de somas.**
CPL de uma semana = gasto da semana ÷ leads da semana, nunca a média dos CPLs diários.
`reach` e `frequency` **não são somáveis** entre dias ou anúncios (a mesma pessoa é contada várias
vezes), por isso não aparecem nos relatórios por campanha.

**7. Por que Postgres e não um lakehouse.**
Um cliente gera milhares de linhas por dia. Spark/Databricks seria custo e complexidade sem retorno.
O mesmo Postgres servirá o estado operacional das próximas fases (fila de aprovações, log de auditoria).

## O que o gerador sintético simula

Rotação de criativos a cada ~30 dias, fadiga de CTR, distribuição de verba por desempenho,
orçamento na campanha (CBO) e no conjunto, atraso de atribuição lead a lead nos leads de pixel e
um **anúncio "isca"** (`Promo Relâmpago - Grátis`) com o menor CPL da conta, mas cujos leads quase
nunca viram venda. A Meta não enxerga isso; é o caso que a Fase 2 (CRM) precisa revelar.

## Validação na conta sandbox da Meta

O cliente da API foi validado numa conta sandbox (conta de mentira, sem veiculação):
`scripts/seed_sandbox.py` cria uma estrutura de campanhas de leads (com travas: só aceita a conta
sandbox e cria tudo pausado), e a pipeline/dbt rodam sobre ela em schemas separados:

```bash
DATA_SOURCE=meta_api META_ACCESS_TOKEN=proxy-injected META_AD_ACCOUNT_ID=<id> \
  RAW_DATASET=raw_meta_sandbox uv run python -m ingestion.pipeline
uv run --env-file .env dbt build --project-dir transform --profiles-dir transform \
  --vars '{raw_schema: raw_meta_sandbox, schema_suffix: _sandbox}'
```

O que a API real ensinou:
- O token precisa ser gerado **na linha da conta sandbox** (ícone "Obter token de acesso"); o token
  genérico do App não enxerga a sandbox.
- A Página precisa aceitar os **Termos de Lead Ads** antes de existir qualquer conjunto de formulário.
  Item de checklist também para a Página do cliente.
- `effective_status` tem valores além de ACTIVE/PAUSED, como **IN_PROCESS** (objeto recém-criado
  ou editado, ainda em processamento). O agente não deve tratar isso como "rodando".

## Limitações conhecidas

- Leitura de anúncios, Insights com métricas e leads ainda não validada com dados reais: a sandbox
  não veicula, então não gera métricas nem leads.
- Uma conta sem nenhum dado de Insights/leads não cria essas tabelas no banco, e os modelos que
  dependem delas falham. Não afeta a conta do cliente, que já tem histórico.
- Se a Meta deixar de devolver uma linha (anúncio, dia) que já foi carregada, o *merge* não a apaga.
  Raro, mas monitorado pela reconciliação de leads.
- Leads de landing page não passam pela API de leads da Meta; virão do site/CRM na Fase 2.
