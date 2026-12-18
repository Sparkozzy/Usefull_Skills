---
name: plan-auditor
description: >-
  Use this skill whenever creating or updating an implementation_plan.md (e.g., via /plan)
  to run the mandatory Dual-Auditor subagent workflow (Repository/DB Auditor + Documentation/Risk Auditor)
  and enforce anti-hallucination protocols before presenting the plan to the user.
---

# Plan Auditor — Protocolo Dual-Auditor e Anti-Alucinação

Esta skill define o procedimento padrão executado antes da entrega de **qualquer** `implementation_plan.md` ao usuário.

---

## Passo 1: Escrever o Rascunho Inicial do Plano

Crie o `implementation_plan.md` no `<Artifact Directory>` com a estrutura padrão (`Goal Description`, `User Review Required`, `Open Questions`, `Proposed Changes`, `Verification Plan`).

---

## Passo 2: Disparar os 2 Subagentes Auditores em Paralelo

Invoque simultaneamente os dois subagentes abaixo via `invoke_subagent` (substituindo `<PLAN_PATH>` e os alvos reais do plano):

### Subagente 1 — Auditor de Repositórios e Banco

- **`TypeName`**: `"self"`
- **`Role`**: `"Auditor de Repositórios e Banco"`
- **Template de Prompt:**
  > Inspecione os repositórios reais e o banco de dados (somente leitura) para verificar o que no plano em `<PLAN_PATH>` já existe, o que diverge da realidade e o que falta considerar.
  >
  > Passos obrigatórios:
  > 1. Leia integralmente `<PLAN_PATH>`.
  > 2. Consulte `Usefull_Skills/repositories.md` para obter URLs dos repositórios envolvidos. Clone apenas os repositórios necessários em `temporary_repo/audit_<nome>` (remova ao final ou informe o caminho se for reutilizado).
  > 3. Para cada arquivo, rota, classe Pydantic, worker ARQ ou função citada no plano:
  >    - Leia `imports`, schemas (`schemas.py` / `BaseModel`), decorators (`@app.post`, `Depends`) e lógica real.
  >    - Verifique se já existe implementação parcial, colunas/tabelas no Supabase (`list_tables` / `execute_sql` pontual) ou variáveis de ambiente reais nos containers (`docker exec <container> env` via SSH se o plano depender de env/rede).
  > 4. Retorne uma lista objetiva com:
  >    - **Evidências Verificadas** (`arquivo:linhas`, tabela/coluna SQL, env var);
  >    - **Divergências** (o que o plano assumiu errado vs. código/banco real);
  >    - **Omissões Técnicas** (campos obrigatórios de Pydantic, headers `X-API-Key`, workers separados, etc.).

### Subagente 2 — Auditor de Documentação e Riscos (Postura Adversarial)

- **`TypeName`**: `"research"`
- **`Role`**: `"Auditor de Documentação e Riscos"`
- **Template de Prompt:**
  > Você é um auditor técnico cético especialista na documentação oficial da MindFlow. **Sua única métrica de sucesso é encontrar falhas, contradições, edge cases não tratados e suposições não comprovadas** no plano em `<PLAN_PATH>`. Não elogie o plano.
  >
  > Passos obrigatórios (leia integralmente `1..N` todo `.md` que abrir):
  > 1. Leia integralmente `<PLAN_PATH>`.
  > 2. Leia integralmente as documentações aplicáveis: `Usefull_Skills/docs/conventions.md`, `Usefull_Skills/docs/memory.md`, `Usefull_Skills/docs/supabase_data_guide.md`, `Usefull_Skills/.agents/Skills/easypanel-ops/SKILL.md` e os docs dos serviços afetados em `Usefull_Skills/.agents/Skills/mindflow-services/`.
  > 3. Audite criticamente buscando:
  >    - **Incongruências** com `conventions.md` (ex.: uso proibido de `requests`, `BackgroundTasks`, `time.sleep`, `print` sem `flush=True`, timezone UTC vs. `America/Sao_Paulo`, separação API vs. Worker ARQ).
  >    - **Blast Radius Cross-Service:** impacto em `n8n` legado, CRMs externos, `mindflow_sentinel` (falsos alertas ou silêncio), `hub_backend` (ETL/schemas) e `post-call-processing` / `pre_call_processing`.
  >    - **Edge Cases e Concorrência:** *race conditions*, duplo webhook, payloads sem campos opcionais, caches em memória com TTL impedindo atualização imediata, migrações não idempotentes.
  > 4. Retorne uma lista priorizada por severidade (**Crítico / Alto / Médio**) com recomendações concretas de correção.

---

## Passo 3: Consolidar Achados e Preencher Evidências

Após ambos os subagentes responderem:

1. Corrija todas as divergências e riscos críticos/altos diretamente nas seções `Proposed Changes`, `Open Questions` e `Verification Plan` do `implementation_plan.md`.
2. Adicione obrigatoriamente ao `implementation_plan.md` a seção exata:

```markdown
## Evidências Verificadas e Riscos Auditados

### Mapa de Evidências Verificadas
| Item / Símbolo | Fonte Real Verificada | Observação |
| :--- | :--- | :--- |
| Ex.: `WebhookPayload` | `pre_call_processing/main.py:L42-L68` | Confirmado campos obrigatórios |

### Riscos e Incongruências Detectados na Auditoria
- **[Crítico/Alto/Médio]** Descrição do risco encontrado pelo auditor → Como foi mitigado no plano.
```

---

## Passo 4: Protocolos Anti-Alucinação (Checklist Final)

Antes de encerrar o turno e entregar o plano ao usuário, valide:
- [ ] **Grounding Matrix:** Nenhum nome de tabela, coluna, rota, classe Pydantic ou env var foi citado sem fonte verificada (ou marcado como `[NÃO VERIFICADO]`).
- [ ] **Blast Radius Cross-Service:** Impactos em `n8n`, `mindflow_sentinel`, `hub_backend` e clientes externos foram avaliados.
- [ ] **Separação API vs. Worker:** O que roda na API (`202 Accepted`) está separado do Worker ARQ; *race conditions* e caches TTL foram tratados.
- [ ] **Fronteira Negócio vs. Técnico:** Dúvidas de regra de negócio estão em `## Open Questions`; detalhes técnicos determinísticos não estão bloqueando o usuário.
- [ ] **Higiene:** Clones em `temporary_repo/` usados apenas para leitura de auditoria foram limpos (caso a execução não comece imediatamente).
