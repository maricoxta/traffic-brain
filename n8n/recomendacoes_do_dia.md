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
2. Os marts precisam existir no Supabase: pipeline de ingestão + `dbt build` rodando contra ele
   todo dia **antes das 8h**.

## Importar

1. n8n → *Create workflow* → menu `⋯` → *Import from file* → `workflows/recomendacoes_do_dia.json`.
2. Conferir as credenciais nos nós Postgres e Gmail.
3. No nó **Enviar e-mail**, trocar `avisos@exemplo.com.br` pelo destinatário real (não versionar).
4. *Execute workflow* para testar; depois ativar (*Active*).

## Se mudar a query

Edite o `.sql` e cole o conteúdo no nó **Montar recomendações**. A mesma mensagem, em texto para
WhatsApp, sai de `scripts/recomendacoes_do_dia.py`.
