# Prompt Science (M-SPEM v2) — O Método Científico Reprodutível Aplicado à Engenharia de Prompts

> **Status do Documento:** Especificação Metodológica Oficial (M-SPEM v2).  
> **Fonte Única de Placar e Hipóteses Ativas:** O placar e o estado vivo das hipóteses residem em [`docs/prompt_hypotheses_ledger.md`](./prompt_hypotheses_ledger.md), gerado automaticamente por [`prompt_science/score.py`](../prompt_science/score.py) a partir do log append-only [`prompt_science/events.jsonl`](../prompt_science/events.jsonl) e sincronizado com o banco de dados do PromptOps.  
> **Inspiração Metodológica:** Arquitetura de Ciência de Dados e MLOps da MindFlow ([`dados.md`](../.agents/dados.md) — Ciclo *Reflexion* e Governança *Experimento → Run → Registry*), **Falseacionismo de Karl Popper**, **Programas de Pesquisa de Imre Lakatos** (núcleo geral vs. condições de escopo) e Desenho de Experimentos Pareados (McNemar / Beta-Binomial).

---

## 1. Da Alquimia e do "Changelog de Cliente" à Ciência Reprodutível

Na versão inicial do método (M-SPEM v1), observou-se um desvio estrutural:
1. Como a unidade de agrupamento era o **Agente Alvo** (ex: `kravi_sac_whatsapp`) e toda alteração literal virava hipótese, o Livro-Razão acumulou regras específicas de clientes/APIs em vez de princípios transferíveis.
2. Como o mesmo agente formulava a hipótese, criava os casos, escolhia o critério de aprovação e digitava os pontos no Markdown, surgiram vieses de confirmação (*escritor de casos de sucesso*), exemplificados pela promoção prematura da antiga `T-01` com casos que continham Contaminação Tipo B (`accountId="singleAccountId"`).

O **M-SPEM v2** corrige ambos os problemas na raiz através de:
- **Regra Estrita de Rodadas (`1 Rodada = 1 ΔP = 1 Hipótese/Teoria`)** operando em dois modos (`APLICAR` vs. `CRIAR`).
- **Separação em 3 Níveis de Abstração** e organização por **Modo de Falha (`FM-01`..`FM-07`)**.
- **9 Salvaguardas Estruturais (S1–S9)** impostas por código.

---

## 2. Paralelo Estrutural Corrigido: Ciência de Dados (`dados.md`) ↔ Prompt Science (`M-SPEM v2`)

| Conceito em Ciência de Dados (`dados.md`) | Equivalente em Prompt Science (`M-SPEM v2`) | Função no Ciclo Científico |
| :--- | :--- | :--- |
| **Problema Científico / Experimento MLflow** | **Modo de Falha Cognitivo (`FM-01` a `FM-07`)** | Agrupa hipóteses gerais (`G-*`) que atacam o mesmo fenômeno em qualquer agente ou cliente. |
| **Hipótese de Feature / Arquitetura** | **Hipótese Geral (`G-*` — Nível 2)** | Princípio estrutural livre de nomes de clientes/tools (validado pelo *Teste do Cliente Apagado*). |
| **Dataset / Domínio de Validação Externa** | **Instância / Replicação por Agente (Nível 1)** | Aplicação de uma `G-*` em um agente real (ex: `kravi_sac_whatsapp`, `hs_naturais_voz`, `ats_ligacao`). |
| **Parâmetros de Configuração do Tenant** | **Especificação do Cliente (Nível 0)** | Dados factuais (telefones, preços, horários) parametrizados dentro do prompt, testados por evals de regressão. |
| **Run Reprodutível + Teste Pareado** | **Rodada A/B Pré-Registrada (`prereg_sha256`)** | Controle ($v_N$) vs. Tratamento ($v_N + \Delta P$), $n \times k$ amostras na temperatura de produção, avaliada por `score.py`. |
| **Model Registry (`Production`)** | **Teoria Consolidada (`🏆 TEORIA`)** | Hipótese que atingiu $\ge 8$ pontos em $\ge 3$ domínios independentes e $\ge 2$ famílias de modelos. |

---

## 3. Regra de Rodadas: `1 Rodada = 1 ΔP = 1 Hipótese/Teoria`

Toda modificação em um prompt ocorre dentro de uma **Rodada Científica ($R_k$)** que altera **um único mecanismo ($\Delta P$)** vinculado a **uma única hipótese/teoria geral (`G-*`)**.
- Uma requisição do usuário pode disparar **múltiplas rodadas sequenciais ($R_1 \rightarrow R_2 \rightarrow \dots$)**, cada uma com seu próprio diff e validação.
- Existem apenas dois modos de rodada:
  1. **Modo `APLICAR` (Replicação):** Quando uma hipótese/teoria `G-*` existente no Livro-Razão cobre o modo de falha. Aplicar a `G-*` em um novo prompt/cliente gera uma **replicação empírica independente**, alimentando o placar daquela `G-*`.
  2. **Modo `CRIAR` (Descoberta):** Quando nenhuma `G-*` cobre o modo de falha observado. O agente formula uma nova `G-*` (que deve passar no lint de generalidade S9) e executa sua primeira replicação.

---

## 4. As 9 Salvaguardas Estruturais (S1–S9)

1. **S1 — Pré-Registro Congelado (`sha256`):** Hipótese alvo, modo (`CREATE`/`APPLY`), descrição da $\Delta P$, casos de teste, critérios positivos/negativos e hiperparâmetros são congelados antes da execução (`validate_and_freeze_prereg`).
2. **S2 — Braço de Controle Obrigatório:** Toda rodada compara pareadamente a versão Controle ($v_N$ sem $\Delta P$) contra a versão Tratamento ($v_N + \Delta P$) nos mesmos casos e na temperatura de produção.
3. **S3 — Placar Derivado por Código (`score.py`):** O agente é proibido de editar pontos manualmente. O placar é calculado a partir do log append-only (`events.jsonl` / tabela `hypothesis_events`).
4. **S4 — Separação de Papéis (`red_team_refuter`):** Os casos de refutação são gerados por um subagente Red-Team cego à implementação $\Delta P$, que enxerga apenas o enunciado geral da hipótese e os schemas MCP.
5. **S5 — Critérios Positivos + Negativos + Anti-Casos ($\ge 20\%$):** Todo caso exige validação positiva (tool e argumentos exatos) e negativa (zero Contaminação Tipo A e Tipo B). Pelo menos $20\%$ dos casos da bateria devem ser **Anti-Casos (`is_anti_case = true`)**, onde a ferramenta/ação NÃO deve disparar (controle de falsos positivos).
6. **S6 — Pacote de Reprodutibilidade (`manifest.json`):** Cada run persiste hashes SHA-256 dos prompts, modelo, temperatura, estatísticas (McNemar, Beta posterior $P(\Delta > 0)$, $\text{pass}^k$) e outputs brutos por amostra.
7. **S7 — Sem Gaveta (*No File-Drawer*):** O evento `run_started` é gravado antes de iniciar as chamadas ao modelo. Experimentos falhos, abortados ou inconclusivos nunca são ocultados.
8. **S8 — Promoção Multi-Domínio e Indexação por Modelo:**
   - `+1 ponto`: Replicação independente aprovada ($P(\Delta > 0) \ge 0.90$ ou McNemar $p \le 0.10$, aprovação $\ge 90\%$, zero contaminação e zero regressão em anti-casos).
   - `-2 pontos`: Falha por contaminação Tipo A/B, regressão em anti-casos ou desempenho inferior ao Controle.
   - `0 pontos`: Inconclusivo (registrado no histórico, sem alterar pontuação).
   - **Teoria (`🏆`)**: $\ge 8$ pontos acumulados em **$\ge 3$ domínios distintos** e **$\ge 2$ famílias de modelos**.
9. **S9 — Lint do Cliente Apagado e Disciplina de Linguagem:** `lint_hypothesis_generality` bloqueia nomes de clientes, APIs ou tools em enunciados gerais (`G-*`), e `lint_scientific_language` bloqueia adjetivos triunfalistas sem lastro estatístico.
10. **S10 — Memória Conversacional Recente Obrigatória em Evals Multi-Turn:** Evals isolados de mensagem única são epistemicamente cegos para decisões contextuais. Casos multi-turn devem injetar a janela recente (`chat_history`).
11. **S11 — Filosofia Low-Model-First (LMF) & Severidade Adaptativa:**
    - Toda nova criação ou teste deve iniciar no degrau mínimo elegível do canal (`T1: gpt-4o-mini` para WhatsApp, Instagram e Voz; `T0: gpt-4.1-nano` para Follow-Up).
    - Severidade popperiana ponderada por custo $r$: $\text{pass}(r) = +1 / (1 + \beta \log_2 r)$ e $\text{fail}(r) = -(2 + \beta \log_2 r)$.
    - $\beta$ inicia brando em $0.25$ e é ajustado automaticamente pelo código com base no *Lazy Escalation Index* ($\text{LEI}_{10}$) das últimas 10 rodadas.
    - **Suficiência Léxica sobre o Quality Gate:** O menor tier que atingir $\ge 90\%$ de aprovação, $100\%$ em anti-casos e zero contaminação A/B vence automaticamente e é gravado na versão pelo agente (sem inventar métricas financeiras subjetivas).
12. **S12 — Controle de Heterogeneidade por Tier & Peças Removíveis (`<scaffolding>`):**
    - O Livro-Razão rastreia a pontuação de cada hipótese discriminada por Tier OpenAI (`T0` a `T3`).
    - Regras e exemplos necessários apenas em modelos menores devem ser envolvidos na tag `<scaffolding tier="T0,T1">...</scaffolding>`, sendo compilados e mantidos em `T0/T1` e removidos automaticamente pelo compilador ao escalar para `T2/T3`, economizando tokens de input e prevenindo *context bloat*.
    - A promoção a **Teoria Consolidada (`🏆`)** exige $\ge 8.0$ pontos, $\ge 3$ domínios distintos, $\ge 2$ **tiers distintos da OpenAI** e aprovação obrigatória com Robustez Descendente em tier baixo (`T0` ou `T1`).

---

## 5. Comandos Operacionais do Harness Científico

```bash
# 1. Validar se o enunciado de uma nova hipótese geral passa no Teste do Cliente Apagado (S9)
.venv/bin/python3 Usefull_Skills/prompt_science/score.py --lint-hypothesis '{"hypothesis_id":"G-EXEMPLO","title":"...","general_statement":"..."}'

# 2. Validar e congelar um pré-registro com hash SHA-256 (S1 e S5)
.venv/bin/python3 Usefull_Skills/prompt_science/score.py --validate-prereg caminho/para/prereg.json

# 3. Regenerar o Livro-Razão (docs/prompt_hypotheses_ledger.md) e a Memória Ativa (active_memory.xml) a partir de events.jsonl (S3)
.venv/bin/python3 Usefull_Skills/prompt_science/score.py --render

# 4. Sincronizar documentos gerados com o banco central do PromptOps
.venv/bin/python3 Usefull_Skills/.agents/Skills/mindflow-services/prompt_ops/scripts/prompt_ops_mcp_bridge.py --cli push-docs --summary "Sincronização M-SPEM v2"
```
