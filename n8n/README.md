# Fluxos do n8n

Fluxos de orquestração exportados do n8n (menu "..." do fluxo → **Export JSON**).
Os arquivos **não contêm segredos**: credenciais aparecem só como referência (id e nome);
os valores ficam guardados no n8n.

Para importar: no n8n, menu "..." → **Import** → arquivo `.json`, e depois reconectar as credenciais.

## `workflows/briefing_lancamento.json`

Gera o briefing de um lançamento com o Claude e pede aprovação humana.

```
Formulário "Novo Lançamento"
  → Claude: gerar briefing (Sonnet, system prompt com o "Método da Casa")
  → Markdown → HTML (chave briefing_html)
  → Página "Revisar briefing" (decisão + comentários, espera até 24h)
  → Switch por decisão (normalizada com trim + ignore case)
      ├─ Aprovado     → tela final
      ├─ Ajustar      → tela final
      └─ Sem resposta → (a definir: avisar alguém)
```

Credenciais necessárias: `Claude - traffic-brain-dev` (chave da API do Claude, num workspace
com limite de gasto).

Decisões e cuidados:
- A resposta da API vem em blocos (`thinking` + `text`); o texto é lido com
  `content.find(c => c.type === "text")`, não por posição.
- A decisão é normalizada (`decisao?.trim()` + Ignore Case): um espaço invisível na opção do
  dropdown já fez a aprovação cair no caminho errado durante os testes.
- O "Método da Casa" no system prompt está vazio de propósito: é o conteúdo do cliente e
  entra na instalação dele, não neste núcleo.
- Antes de publicar: ligar autenticação no formulário (a URL de produção é pública) e tratar a
  saída "Sem resposta".
