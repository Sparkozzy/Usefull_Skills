---
description: Regra automática de governança e auditoria obrigatória pré-entrega para qualquer implementation_plan.md (Opção A + validação estrutural de evidências).
---

# Governança e Auditoria Obrigatória de Planos (`plan-governance`)

Esta regra aplica-se a **100% dos planos (`implementation_plan.md`)** criados ou editados neste workspace, sem exceções.

## 1. Pré-Requisito de Auditoria por Subagentes (Dual-Auditor)

Sempre que você criar ou editar um `implementation_plan.md` para entrega ao usuário (`RequestFeedback: true`), **ANTES** de encerrar o turno e entregar o plano:

1. Carregue integralmente a skill [`.agents/skills/plan-auditor/SKILL.md`](file:///c:/Users/kaila/OneDrive/Mind_all/.agents/skills/plan-auditor/SKILL.md).
2. Dispare **em paralelo** os dois subagentes auditores obrigatórios:
   - **Subagente 1 (`TypeName: "self"`, `Role: "Auditor de Repositórios e Banco"`):** Inspeciona os repositórios reais envolvidos (`temporary_repo/`), schemas Pydantic, rotas, workers ARQ, `env` real via SSH (quando aplicável) e Supabase (somente leitura) para validar o que já existe versus o que o plano propõe.
   - **Subagente 2 (`TypeName: "research"`, `Role: "Auditor de Documentação e Riscos"`):** Revisa o plano com postura estritamente cética/adversarial contra toda a documentação oficial (`conventions.md`, `System_prompt.md`, `dados.md`, `prompt_engineer.md`, `mindflow-services`, `easypanel-ops`, `supabase_data_guide.md`, `memory.md`), buscando incongruências, *edge cases*, *race conditions* e impactos em outros serviços.
3. Consolide os achados dos dois subagentes no `implementation_plan.md`, corrigindo divergências antes de entregar.
4. Inclua obrigatoriamente no `implementation_plan.md` a seção `## Evidências Verificadas e Riscos Auditados` contendo:
   - **Mapa de Evidências Verificadas** (arquivo/linha, consulta SQL ou `env` real checado);
   - **Riscos e Incongruências Detectados na Auditoria** e como o plano os mitiga.
5. Remova clones temporários em `temporary_repo/` utilizados apenas para a auditoria se a execução não for imediata.

## 2. Protocolos Anti-Alucinação Obrigatórios em Planos

Todo plano deve aplicar os 6 protocolos descritos em `.agents/skills/plan-auditor/SKILL.md`:
1. **Grounding Matrix (Evidência Antes de Afirmação)** — zero nomes de colunas, rotas, classes ou env vars inventados.
2. **Blast Radius Cross-Service** — impacto em `n8n`, `mindflow_sentinel`, `hub_backend` e CRMs externos.
3. **Separação API vs. Worker & Concorrência** — limites de API (`202`), Worker ARQ, *race conditions* e caches TTL.
4. **Blind Adversarial Audit** — subagente de riscos instruído a refutar, não aprovar.
5. **Fronteira Negócio vs. Técnico** — separar `## Open Questions` (negócio) de execução técnica determinística.
6. **Pré-Check de Ambiente Real (SSH/Easypanel)** — nunca presumir rede Docker ou `REDIS_URL` compartilhada entre projetos.
