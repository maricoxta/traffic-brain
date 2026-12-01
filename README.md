# traffic-brain

[![ci](https://github.com/maricoxta/traffic-brain/actions/workflows/ci.yml/badge.svg)](https://github.com/maricoxta/traffic-brain/actions/workflows/ci.yml)

Cérebro de tráfego pago para uma conta de **geração de leads** na Meta (Facebook/Instagram Ads).

> **Em uma frase:** pipeline incremental da Meta Marketing API com dlt + dbt sobre Postgres, que
> cruza anúncios com vendas reais para responder "qual anúncio **vende**?", não só "qual gera lead
> barato?", e manda as recomendações do dia por e-mail.

**Destaques de engenharia:** reprocessamento de janela de atribuição (merge idempotente) ·
contrato de fonte trocável (sintética ↔ API real) · SCD2 com snapshots · PII em SHA-256 (LGPD) ·
testes de reconciliação no dbt · CI que roda a pipeline inteira num Postgres descartável ·
custo de infraestrutura **R$ 0** (GitHub Actions + Supabase gratuito).

O objetivo final é um sistema que faz o trabalho operacional de um gestor de tráfego: monitorar,
diagnosticar, recomendar e (com guardrails) agir. A autonomia cresce por fases:

| Fase | Entrega | Status |
|---|---|---|
| 1 | Ingestão somente leitura da Meta + modelagem + KPIs | ✅ com dados sintéticos; cliente validado na sandbox da Meta |
| 2 | Cruzar leads com as vendas (custo por **venda**, não só por lead) | 🟡 atribuição pronta no dbt; falta o conector real da Greenn |
| 3 | Diagnóstico e recomendação (sem executar) | 🟡 regras explícitas no dbt + e-mail diário via n8n |
| 4 | Execução de ações com aprovação humana + log de auditoria | ⏳ (tabelas de decisão já existem em `ops`) |
| 5 | Autonomia limitada por guardrails | ⏳ |

## Arquitetura

```mermaid
flowchart LR
  M[Meta Marketing API] --> D
  S[Fonte sintética<br/>mesmo formato da Graph API] --> D
  G[Greenn · vendas<br/>sintético por enquanto] --> D
  D[dlt · Python<br/>merge idempotente<br/>janela de 28 dias] --> R[(Postgres<br/>raw_meta)]
  R --> DBT[dbt<br/>staging → intermediate → marts<br/>snapshots SCD2 + testes]
  DBT --> MT[(marts)]
  MT -- "SELECT only" --> N[n8n · 8h<br/>e-mail de recomendações]
  GA[GitHub Actions<br/>ci.yml a cada push<br/>daily_load.yml 06:17] -.orquestra.-> D
  GA -.-> DBT
```

- **Ingestão:** Python + [dlt](https://dlthub.com), em `ingestion/` (`DATA_SOURCE=synthetic | meta_api`)
- **Banco:** Postgres (local em dev; Supabase em produção)
- **Transformação e testes:** dbt-core, em `transform/`
- **Orquestração:** GitHub Actions (`ci.yml` em todo push; `daily_load.yml` diário)
- **Entrega:** n8n lê os marts com um usuário só-leitura e envia o e-mail das 8h (ver [`n8n/`](n8n/README.md))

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
| `marts.fct_leads` | lead | leads de formulário, sem PII em texto puro, prontos para cruzar com as vendas |
| `marts.fct_vendas` | venda paga | venda atribuída a um anúncio (UTM ou lead) ou marcada como orgânica |
| `marts.rpt_campaign_kpis_daily` | campanha × dia | CPL, CTR, CPM, taxa clique → lead |
| `marts.rpt_ad_fatigue` | anúncio × dia | CTR dos últimos 7 dias vs. lançamento; flag de fadiga |
| `marts.rpt_resumo_perpetuo` | 1 linha | foto dos últimos 14 dias e meta de custo por venda (média de 28 dias) |
| `marts.rpt_recomendacoes` | anúncio ativo | pausar / escalar / "isca", com a justificativa em números |
| `snapshots.snap_meta__*` | versão da entidade | histórico de status e orçamento (base para auditar o agente) |

### Atribuição de vendas (`int_vendas_atribuidas`)

Cada venda é ligada ao anúncio que a gerou, em ordem de confiança:
1. **UTM do link** (`utm_content` = id do anúncio): vendas que vieram de landing page.
2. **Lead de formulário** com o mesmo e-mail ou telefone (comparando os **hashes**), cadastrado até
   30 dias antes da compra. Havendo vários, vale o mais recente (último toque).
3. Nenhum dos dois: venda **orgânica**, que não conta para os anúncios.

### Recomendações (`rpt_recomendacoes`)

O "cérebro" na forma mais simples: regras explícitas, com limites editáveis em `dbt_project.yml`
(`vars.regras`). Exemplo: só julgar um anúncio depois de gastar 2× o custo por venda médio; pausar
acima de 1,8×; escalar abaixo de 0,6× com pelo menos 2 vendas em 14 dias. A janela é de 14 dias
porque, com poucas vendas por anúncio, 7 dias é ruído. Regra antes de LLM: auditável, barata e
fácil de explicar para o dono da conta.

### Qualidade de dados

| Teste | Garante |
|---|---|
| `assert_clicks_consistent` | cliques no link ≤ cliques totais ≤ impressões |
| `assert_lead_breakdown_consistent` | leads totais = formulário + landing page |
| `assert_form_leads_reconcile` (warn) | leads dos Insights batem com os leads individuais da API |
| `assert_venda_depois_do_lead` | nenhuma venda atribuída a um lead criado depois dela |
| `non_negative`, `unique_combination_of_columns` | testes genéricos próprios (gasto ≥ 0, grão único) |
| `dbt source freshness` | a carga do dia chegou (roda na CI e no job diário) |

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
normalizados e gravados como SHA-256; as vendas recebem a mesma regra, e o cruzamento é feito hash com hash.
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
nunca viram venda. A Meta não enxerga isso: só o cruzamento com as vendas revela, e a regra "isca" de `rpt_recomendacoes` existe para pegar esse caso.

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
- Leads de landing page não passam pela API de leads da Meta; as vendas que vêm deles são atribuídas pela UTM.
- As vendas da Greenn ainda vêm só da fonte sintética; o conector real (API/webhook) entra quando houver acesso.
