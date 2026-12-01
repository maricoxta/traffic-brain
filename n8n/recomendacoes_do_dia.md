# Fluxo n8n: Recomendações do dia (perpétuo)

```
Todo dia às 8h (America/Sao_Paulo) → Montar recomendações (Postgres, só leitura) → Enviar e-mail (Gmail, HTML)
```

- **Toda a lógica fica fora do n8n.** As regras estão no dbt (`rpt_recomendacoes`, limites em
  `vars.regras`); o texto do e-mail está em [`sql/recomendacoes_do_dia.sql`](sql/recomendacoes_do_dia.sql),
  versionado. O n8n só agenda, consulta e envia. Trocar de ferramenta depois é barato.
- **Só leitura.** O `n8n_app` recebe apenas `SELECT` nos marts (migração
  [`005`](../db/migrations/005_marts_leitura_n8n.sql)). Nada é alterado nas campanhas.
- **Nomes escapados.** Nomes de anúncio vêm da conta da Meta e são escapados antes de entrar no HTML.

## Pré-requisitos

1. Migração 005 aplicada no Supabase (SQL Editor), depois da 002.
2. Os marts precisam existir no Supabase. Quem cuida disso é o job
   [`daily_load.yml`](../.github/workflows/daily_load.yml) do GitHub Actions, às 06:17 (ingestão + `dbt build`).
   Configuração em *Settings → Secrets and variables → Actions*:

   | Tipo | Nome | Valor |
   |---|---|---|
   | Secret | `PG_HOST` | host do *session pooler* do Supabase |
   | Secret | `PG_PORT` | `5432` |
   | Secret | `PG_USER` | `postgres.<ref do projeto>` |
   | Secret | `PG_PASSWORD` | senha do banco (a do usuário `postgres`, não a do `n8n_app`) |
   | Secret | `PG_DATABASE` | `postgres` |
   | Variable | `DATA_SOURCE` | `synthetic` (por enquanto) |
   | Variable | `RAW_DATASET` | `raw_synthetic` (nunca misturar com dado real) |
   | Variable | `PRODUCTION_ENABLED` | `true` (liga o agendamento) |

   Se a carga falhar, o e-mail das 8h sai com o assunto **"⚠️ Dados desatualizados"**.

## Importar

1. n8n → *Create workflow* → menu `⋯` → *Import from file* → `workflows/recomendacoes_do_dia.json`.
2. Conferir as credenciais nos nós Postgres e Gmail.
3. No nó **Enviar e-mail**, trocar `avisos@exemplo.com.br` pelo destinatário real (não versionar).
4. *Execute workflow* para testar; depois ativar (*Active*).

## Se mudar a query

Edite o `.sql` e cole o conteúdo no nó **Montar recomendações**. A mesma mensagem, em texto para
WhatsApp, sai de `scripts/recomendacoes_do_dia.py`.
