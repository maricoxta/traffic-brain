# Fluxos do n8n

Fluxos de orquestração exportados do n8n (menu "..." do fluxo → **Export JSON**).
Os arquivos **não contêm segredos**: credenciais aparecem só como referência (id e nome);
os valores ficam guardados no n8n.

Para importar: no n8n, menu "..." → **Import** → arquivo `.json`, e depois reconectar as credenciais.

## `workflows/briefing_lancamento.json`

Gera o briefing de um lançamento com o Claude, grava tudo no banco e pede aprovação humana.

```
Formulário "Novo Lançamento"
  → Claude: gerar briefing (Sonnet, system prompt com o "Método da Casa")
  → Salvar briefing (Postgres: ops.lancamentos + ops.briefings, devolve briefing_id)
  → Markdown → HTML (chave briefing_html)
  → Página "Revisar briefing" (decisão + comentários, espera até 24h)
  → Registrar decisão (Postgres: ops.decisoes, devolve a decisão normalizada)
  → Switch por decisão
      ├─ aprovado     → tela final
      ├─ ajustar      → tela final
      └─ sem_resposta → (a definir: avisar alguém)
```

Credenciais necessárias:
- `Claude - traffic-brain-dev`: chave da API do Claude, num workspace com limite de gasto.
- `Supabase traffic-brain-dev (n8n_app)`: Postgres pelo **session pooler** (IPv4), usuário
  `n8n_app.<ref do projeto>`, SSL `Require` + **CA Certificate** do Supabase (Database → Settings →
  SSL Configuration). Nunca usar "Ignore SSL Issues".

As consultas estão em `sql/` e as tabelas em `../db/migrations/`.

Decisões e cuidados:
- A resposta da API vem em blocos (`thinking` + `text`); o texto é lido com
  `content.find(c => c.type === "text")`, não por posição.
- **Simplify Output desligado** no nó do Claude: sem isso, `usage` (tokens) e `model` não chegam e
  o custo por briefing não é gravado. Custo medido no protótipo: ~US$ 0,04 por briefing (Sonnet 5.5).
- Consultas sempre **parametrizadas** (`$1`, `$2`... via Query Parameters), nunca concatenando texto
  do formulário no SQL.
- A decisão é normalizada no banco (`aprovado` / `ajustar` / `sem_resposta`), e o Switch compara com
  esses valores. Um espaço invisível na opção do dropdown já fez a aprovação cair no caminho errado.
- O usuário `n8n_app` só tem `select`/`insert`: o histórico não pode ser alterado nem apagado pelo n8n.
- O "Método da Casa" no system prompt está vazio de propósito: é o conteúdo do cliente e
  entra na instalação dele, não neste núcleo.
- Antes de publicar: ligar autenticação no formulário (a URL de produção é pública) e tratar a
  saída "Sem resposta".
