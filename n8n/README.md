# Fluxos do n8n

Fluxos de orquestração exportados do n8n (menu "..." do fluxo → **Export JSON**).
Os arquivos **não contêm segredos**: credenciais aparecem só como referência (id e nome);
os valores ficam guardados no n8n.

Para importar: no n8n, menu "..." → **Import** → arquivo `.json`, e depois reconectar as credenciais.

## `workflows/briefing_lancamento.json`

Gera o briefing de um lançamento com o Claude, grava tudo no banco, pede aprovação humana e,
em caso de ajuste, reescreve com base nos comentários (até 3 versões).

```
Formulário "Novo Lançamento"
  → Claude: gerar briefing (Sonnet, system prompt com o "Método da Casa")
  → Salvar briefing (v1: ops.lancamentos + ops.briefings)
  → Markdown → HTML  ◄──────────────────────────────────────────────┐
  → Página "Revisar briefing" (decisão + comentários, espera até 24h)│
  → Registrar decisão (ops.decisoes, devolve a decisão normalizada)  │
  → Switch por decisão                                               │
      ├─ aprovado     → Tela: aprovado                               │
      ├─ ajustar      → Limite de versões (versão < 3?)              │
      │                   ├─ sim → Claude: reescrever → Salvar versão┘
      │                   └─ não → Tela: limite de ajustes
      └─ sem_resposta → Avisar: briefing parado (e-mail via Gmail)
```

Ciclo de versões: as duas rotas de gravação ("Salvar briefing" e "Salvar versão") devolvem o mesmo
formato (`briefing_id`, `lancamento_id`, `versao`, `conteudo_md`) e entram no mesmo Markdown. Nós
que rodam várias vezes no ciclo são lidos com `.last()` (a passagem mais recente); o formulário
inicial, que roda uma vez, com `.first()`. O número da versão vem do banco.

Credenciais necessárias:
- `Claude - traffic-brain-dev`: chave da API do Claude, num workspace com limite de gasto.
- Gmail (OAuth): envia o aviso de briefing parado. No repositório, o destinatário é um placeholder
  (`avisos@exemplo.com.br`); o endereço real fica só no n8n. Em produção, enviar de uma conta da empresa.
- `Supabase traffic-brain-dev (n8n_app)`: Postgres pelo **session pooler** (IPv4), usuário
  `n8n_app.<ref do projeto>`, SSL `Require` + **CA Certificate** do Supabase (Database → Settings →
  SSL Configuration). Nunca usar "Ignore SSL Issues".

As consultas estão em `sql/` e as tabelas em `../db/migrations/`.

Decisões e cuidados:
- A resposta da API vem em blocos (`thinking` + `text`); o texto é lido com
  `content.find(c => c.type === "text")`, não por posição.
- **Simplify Output desligado** no nó do Claude: sem isso, `usage` (tokens) e `model` não chegam e
  o custo por briefing não é gravado. Custo medido no protótipo: ~US$ 0,04 por briefing (Sonnet 5.5).
- `maxTokens` = 8000 nos dois nós do Claude: com 4000, as reescritas eram cortadas. O motivo de parada
  fica em `ops.briefings.stop_reason` (`max_tokens` = cortado), com regra de formato no banco.
  As reescritas tendem a crescer a cada versão (3,7k → 5,3k → 7,2k tokens no teste).
- Consultas sempre **parametrizadas** (`$1`, `$2`... via Query Parameters), nunca concatenando texto
  do formulário no SQL.
- A decisão é normalizada no banco (`aprovado` / `ajustar` / `sem_resposta`), e o Switch compara com
  esses valores. Um espaço invisível na opção do dropdown já fez a aprovação cair no caminho errado.
- O usuário `n8n_app` só tem `select`/`insert`: o histórico não pode ser alterado nem apagado pelo n8n.
- O "Método da Casa" no system prompt está vazio de propósito: é o conteúdo do cliente e
  entra na instalação dele, não neste núcleo.
- Revisão sem resposta em 24h: o "Registrar decisão" grava `sem_resposta` e o fluxo envia o aviso.
  Para testar, reduzir temporariamente o Limit Wait Time para 1 minuto e voltar para 24 horas depois.
- Antes de publicar: ligar autenticação no formulário (a URL de produção é pública).
