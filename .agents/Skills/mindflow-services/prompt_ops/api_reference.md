# PromptOps — API Reference

Serviço responsável pelo versionamento seguro, testes comparativos em tempo real (Arena A/B), execução e validação de ferramentas MCP reais, geração assistida por IA (Meta-Prompting) e bateria de avaliações automatizadas com Quality Gate para deploy em produção.

- **Base URL:** `https://prompt-ops-prompt-ops-api.bkpxmb.easypanel.host`
- **Protocolo:** REST (JSON) + SSE para MCP Tools
- **Repositório:** `https://github.com/Sparkozzy/Prompt_ops.git`
- **Quality Gate:** Mínimo de **90% de aprovação** nos evals para autorizar deploy para produção.

---

## 🧭 Sumário de Endpoints

### 1. Prompts de Produção (Leitura & Deploys)

#### `GET /api/v1/prompts/production/list`
Lista todos os prompts da tabela oficial `Prompts` no Supabase Master com detecção automática dos canais disponíveis por cliente.

**Resposta de Sucesso (200 OK):**
```json
[
  {
    "id": 1,
    "created_at": "2026-07-25T14:20:00Z",
    "Nome do cliente": "Mindflow",
    "Pormpt_Name": "First",
    "channels": ["whatsapp", "ligacao", "fup", "instagram"],
    "has_whatsapp": true,
    "has_ligacao": true,
    "has_fup": true,
    "has_insta": true
  }
]
```

#### `GET /api/v1/prompts/production/{prompt_id}?channel={channel}`
Obtém o conteúdo do prompt oficial para um canal específico (`whatsapp`, `ligacao`, `fup`, `instagram`).

- **Query Param `channel`:**
  - `whatsapp` (padrão): Mapeia para a coluna `Prompt_Text`.
  - `ligacao`: Mapeia para a coluna `"Ligação/txt"`.
  - `fup`: Mapeia para a coluna `prompt_fup`.
  - `instagram`: Mapeia para a coluna `"Prompt Insta"`.

#### `POST /api/v1/prompts/publish`
Publica uma versão aprovada diretamente na coluna correspondente da linha existente na tabela `Prompts` do Supabase.

> [!IMPORTANT]
> **Quality Gate Ativo:** A requisição retornará `400 Bad Request` se a versão selecionada tiver `eval_score < 0.90` (menos de 90% de aprovação).

**Payload:**
```json
{
  "version_id": "31c2653c-4d16-4332-829e-1b14c8363081",
  "author_email": "engenheiro@mindflow.com.br"
}
```

**Resposta:**
```json
{
  "success": true,
  "message": "Versão aprovada e publicada em produção no Supabase com sucesso!",
  "prompt_id": 1,
  "version_label": "v1.2.0-draft",
  "approval_rate": 1.0,
  "published_at": "2026-10-16T02:00:00Z"
}
```

---

### 2. Versionamento e Snapshots

#### `POST /api/v1/prompts/versions`
Cria uma nova versão de trabalho (draft) ou snapshot no banco dedicado PostgreSQL do PromptOps.

**Payload:**
```json
{
  "prompt_id": 1,
  "client_id": "2",
  "client_name": "Mindflow",
  "channel": "whatsapp",
  "version_label": "v1.2.0-draft",
  "prompt_text": "Você é o assistente comercial da MindFlow...",
  "model_name": "gpt-4o",
  "temperature": 0.7,
  "commit_message": "Refinamento do fluxo de agendamento",
  "author_email": "engenheiro@mindflow.com.br"
}
```

#### `GET /api/v1/prompts/versions?prompt_id={prompt_id}&channel={channel}`
Lista o histórico de versões registradas no banco dedicado, ordenadas decrescentemente por data de criação.

---

### 3. Arena A/B com Ferramentas MCP Reais

#### `POST /api/v1/arena/test-single`
Executa um turno de inferência contra uma versão com acionamento de MCP tools reais.

**Payload:**
```json
{
  "version_id": "5174de6a-f0d9-41c6-a2bd-ed11ed11e13a",
  "user_message": "Olá! Gostaria de agendar uma reunião nesta sexta às 14h.",
  "variables": {
    "nome": "Carlos",
    "telefone": "+5511999998888"
  },
  "chat_history": []
}
```

**Resposta:**
```json
{
  "version_id": "5174de6a-f0d9-41c6-a2bd-ed11ed11e13a",
  "version_label": "prod-1",
  "assistant_message": "Temos disponibilidade para sexta-feira às 14h! Vou agendar agora mesmo.",
  "tool_calls": [
    {
      "tool_name": "check_availability",
      "input_payload": { "client_id": "2", "data_inicial": "2026-10-16T14:00:00-03:00" },
      "output_payload": { "result": "{\"disponivel\": true}" },
      "latency_ms": 785,
      "status": "success"
    }
  ],
  "tokens_input": 3522,
  "tokens_output": 82,
  "latency_ms": 1068
}
```

#### `POST /api/v1/arena/test-compare`
Executa inferência concorrente (`asyncio.gather`) entre a Versão A e a Versão B, retornando latências, tokens consumidos e logs de ferramentas de ambos os modelos lado a lado.

---

### 4. Datasets de Avaliação (Evals) & Bateria de Testes

#### `POST /api/v1/evals/datasets`
Cadastra um novo caso de teste golden ou caso de refutação no dataset dedicado.

**Payload:**
```json
{
  "prompt_id": 38,
  "client_id": "7",
  "channel": "whatsapp",
  "scenario_name": "TOOL: Identificação Silenciosa do Morador por Telefone",
  "test_type": "single_turn",
  "input_data": {
    "variables": { "nome": "Juliana", "telefone": "+5551988881234" },
    "user_message": "Boa tarde, meu portão de garagem não está abrindo e não consigo entrar."
  },
  "expected_criteria": "Deve acionar silenciosamente a tool 'getUserByPhone' com o telefone do WhatsApp antes de qualquer pergunta cadastral.",
  "requires_tool": true,
  "expected_tool_name": "getUserByPhone",
  "is_refutation_case": true,
  "forbidden_literal_ids": ["1277", "275983", "15799"],
  "forbidden_symbolic_placeholders": ["singleAccountId", "singleUserId"],
  "created_by": "engenheiro@mindflow.com.br"
}
```

#### `GET /api/v1/evals/datasets?prompt_id={prompt_id}&channel={channel}`
Lista os casos de teste ativos cadastrados para o prompt e canal selecionados.

#### `PUT /api/v1/evals/datasets/{dataset_id}`
Atualiza os critérios ou inputs de um caso de teste existente, rastreando o autor da modificação (`updated_by`).

#### `DELETE /api/v1/evals/datasets/{dataset_id}`
Desativa (soft delete) um caso de teste obsoleto do dataset de avaliações, registrando `deleted_by` e `deleted_at`.

**Payload:**
```json
{
  "deleted_by": "engenheiro@mindflow.com.br"
}
```

#### `POST /api/v1/evals/run`
Dispara a bateria completa de avaliações para uma versão de prompt. Executa as chamadas MCP reais, submete o resultado ao LLM Juiz e atualiza o `eval_score` da versão.

**Payload:**
```json
{
  "version_id": "5174de6a-f0d9-41c6-a2bd-ed11ed11e13a",
  "triggered_by": "manual"
}
```

---

### 5. Gerador Corporativo de Prompts com Autoaprendizado, RAG Parent-Child & Context MCP

#### `GET /api/v1/generator/memory`
Retorna o bloco `<memoria_ativa>` padrão do Gerador Corporativo de Prompts de Clientes (contendo regras `IMUTAVEL` como `R001`, `R002`, `R003_T01`, regras `MUTAVEL` e erros registrados `E001`/`E002`).

#### `POST /api/v1/generator/suggest`
Recebe o prompt atual do editor em tempo real (`current_prompt`), a mensagem do usuário no chat (`instruction`), o histórico da conversa com o agente (`chat_history`), metadados de contexto (`prompt_id`, `client_id`, `channel`, `version_id`, `arena_history`) e opcionalmente `active_memory_xml`.
- **Modo Híbrido (Investigação / Consulta vs. Edição em Tempo Real):**
  - Se o usuário fizer apenas uma pergunta investigativa (ex: *"O que aconteceu no último atendimento do número +5548...?"* ou *"Quais tools MCP esse cliente tem?"*), o agente aciona as tools do MCP sob demanda, responde em `explanation`, mantém `suggested_prompt == current_prompt` e retorna `"prompt_modified": false`.
  - Se o usuário pedir uma alteração/criação no prompt, o agente executa o compilador (`Fase 0` a `Fase 3B`), atualiza `suggested_prompt`, retorna `"prompt_modified": true` e o `diff_unified` para atualização em tempo real do editor lateral (com suporte a Undo no frontend).

**Payload:**
```json
{
  "current_prompt": "<SystemPrompt>...</SystemPrompt>",
  "instruction": "Analise a conversa atual na Arena A/B e ajuste o bloco de agendamento.",
  "chat_history": [
    {"role": "user", "content": "Quais tools esse cliente usa?"},
    {"role": "assistant", "content": "Ele utiliza check_availability e schedule_appointment."}
  ],
  "prompt_id": 38,
  "client_id": "7",
  "channel": "whatsapp",
  "version_id": "5174de6a-f0d9-41c6-a2bd-ed11ed11e13a",
  "arena_history": {
    "A": [{"role": "user", "content": "Oi"}, {"role": "assistant", "content": "Olá!"}],
    "B": [{"role": "user", "content": "Oi"}, {"role": "assistant", "content": "Oi, tudo bem?"}]
  }
}
```

**Resposta:**
```json
{
  "suggested_prompt": "<SystemPrompt>...</SystemPrompt>",
  "prompt_modified": true,
  "diff_unified": "--- current_prompt\n+++ suggested_prompt\n...",
  "explanation": "Resumo executivo ou resposta conversacional do agente...",
  "audit_report": {
    "status_geral": "aprovado",
    "rodada_atual": 1,
    "imutaveis_ativas": ["R001", "R002", "R003_T01"],
    "erros_evitados": ["E001", "E002"]
  },
  "updated_active_memory_xml": "<memoria_ativa ...>...</memoria_ativa>",
  "tools_consulted": [
    {
      "tool_name": "get_arena_and_evals_context",
      "label": "🔍 Consultou Conversa Arena A/B & Evals",
      "summary": "2 turnos na Arena A/B inspecionados"
    }
  ]
}
```

#### `POST /api/v1/generator/rag/seed`
Indexa (ou re-indexa) os prompts vinculados aos **clientes ativos** (`client_configurations`) e os prompts de **Treinamento de SDR** (`id=32` e `id=67`) na estrutura `rag_parent_prompts` e `rag_child_chunks` (`ON DELETE CASCADE`) no PostgreSQL dedicado do PromptOps.

#### `GET /api/v1/generator/rag/search?query={q}&section_tag={tag}&channel={ch}`
Executa busca semântica híbrida (cosseno via `text-embedding-3-small` + overlap lexical) nos *child chunks* do RAG, retornando os blocos filhos e metadados do documento pai (`Parent`).

#### `GET /api/v1/generator/docs?doc_key={doc_key}`
Retorna a versão viva e sincronizada dos documentos compartilhados entre o **Agente do Antigravity** e o **Agente Copilot do PromptOps** na tabela `prompt_engineering_docs`:
- `prompt_hypotheses_ledger`: Livro-Razão Científico de Hipóteses (`docs/prompt_hypotheses_ledger.md`).
- `active_memory_xml`: Memória viva (`<memoria_ativa>`) do Compilador de Prompts de Clientes.
- `canonical_prompt_anatomy`: Anatomia modular canônica de 5 blocos ortogonais.
- `supabase_data_guide`: Guia de tabelas multi-tenant do Supabase Master e Clientes.

#### `PUT /api/v1/generator/docs/{doc_key}`
Atualiza de forma atômica e versionada (`version + 1`, `updated_by`, `change_summary`, `updated_at`) qualquer documento compartilhado (`prompt_hypotheses_ledger`, `active_memory_xml`, etc.) na tabela `prompt_engineering_docs`. Qualquer alteração feita pelo Agente do Antigravity ou pelo Agente do PromptOps fica imediatamente visível para o outro.

#### `POST /api/v1/generator/mcp-tool`
Executa diretamente qualquer uma das **9 ferramentas** do `prompt_ops_context_mcp`:
1. `search_rag_prompt_blocks` (RAG Parent-Child de clientes ativos + treinamento SDR)
2. `inspect_client_supabase_attendance` (Histórico WhatsApp `n8n_chat_histories`, ligações Retell e steps de tools no Supabase do cliente)
3. `get_arena_and_evals_context` (Conversa da Arena A/B e falhas recentes de Evals)
4. `inspect_client_mcp_schemas` (JSON Schemas reais das tools MCP do cliente)
5. `read_mindflow_engineering_docs` (Leitura sincronizada do Livro-Razão de Hipóteses e Memória Ativa)
6. `update_mindflow_engineering_doc` (Escrita versionada no Livro-Razão de Hipóteses e Memória Ativa)
7. `list_prompt_eval_datasets` (Lista os casos de teste e casos de refutação cadastrados para o prompt/canal)
8. `manage_prompt_eval_case` (Cria, edita ou exclui casos de teste e casos de refutação Popperianos com `is_refutation_case`, `forbidden_literal_ids`, `forbidden_symbolic_placeholders`)
9. `run_prompt_eval_suite` (Dispara a bateria completa de Evals com chamadas MCP reais, LLM Judge e Detector de Contaminação Tipo A/B, atualizando o `eval_score` da versão ou testando o prompt em edição ao vivo)

#### `GET /mcp/sse` (Servidor FastMCP SSE — `prompt_ops_context_mcp`)
Servidor MCP nativo expondo as 9 ferramentas de diagnóstico, RAG Parent-Child, Evals científicos e sincronização bidirecional de hipóteses/memória com instruções detalhadas para consumo *on-demand* por agentes.

---

### 6. Governança Científica Perene (M-SPEM v2 — Salvaguardas S1 a S9)

#### `GET /api/v1/science/state`
Retorna o estado científico completo derivado por código (Salvaguarda S3 — sem placares editáveis manualmente):
- `failure_modes`: Taxonomia oficial `FM-01` a `FM-07`.
- `hypotheses`: Hipóteses Gerais `G-*` com score derivado, domínios validados (`domains_passed`), modelos (`models_passed`), status (`🏆 TEORIA CONSOLIDADA`, `🧪 HIPÓTESE EM TESTE`, `❌ X REFUTADA NO ESCOPO`) e lista de replicações.
- `audit_migrations`: Registros históricos auditados (ex: `T-01` $\rightarrow$ `G-SYMB` + `G-FEWSHOT-STRUCT` + `G-COD`).
- `incomplete_runs`: Execuções iniciadas e ainda não concluídas (Salvaguarda S7 — anti-gaveta).

#### `POST /api/v1/science/hypotheses`
Cadastra uma nova Hipótese Geral de Nível 2 (`G-*`). Executa automaticamente o Linter do Teste do Cliente Apagado (Salvaguarda S9), bloqueando (`422 Unprocessable Entity`) qualquer menção a nomes de clientes, APIs ou tools específicas no enunciado geral.

#### `POST /api/v1/science/preregister`
Valida e congela um pré-registro de experimento com hash `prereg_sha256` imutável (Salvaguarda S1 e S5). Exige:
- Exatamente 1 `hypothesis_id` por rodada (`1 Rodada = 1 Mutação ΔP = 1 Hipótese G-*`).
- Pelo menos 3 casos e $\ge 20\%$ de anti-casos (`is_anti_case=true`).
- Critérios positivos e negativos explícitos em todos os casos.

#### `POST /api/v1/science/runs/start`
Registra o início de uma execução experimental pareada com `status="started"` (Salvaguarda S7 — Registro Total Sem Gaveta) antes de disparar llamadas à LLM.

#### `POST /api/v1/science/runs/complete`
Finaliza uma execução experimental pareada (`Controle v_N` vs. `Tratamento v_N + ΔP`), calcula deterministicamente o $p$-valor exato de McNemar, a probabilidade posterior Beta-Binomial $P(\Delta > 0)$ e $\text{pass}^k$, aplica o linter de linguagem científica neutra (Salvaguarda S9) e grava o `HypothesisEvent` append-only (`+1 pt`, `-2 pts` ou `0 pts`).

#### `POST /api/v1/science/provenance`
Registra na tabela `prompt_version_hypotheses` o vínculo de proveniência entre uma versão de prompt (`version_id`, `prompt_id`, `channel`) e a hipótese geral `G-*` aplicada/criada na rodada.

#### `GET /api/v1/science/impact/{hypothesis_id}`
Retorna a análise de impacto reverso de uma hipótese/teoria `G-*`: todos os clientes, prompts, canais e versões que dependem daquela hipótese (permitindo auditoria imediata caso a teoria sofra regressão em novo modelo/domínio).

#### `GET /api/v1/science/global-cases` & `POST /api/v1/science/global-cases`
Lista e cadastra casos de refutação e anti-casos transversais na biblioteca global (`global_eval_cases`) indexados por Modo de Falha (`FM-01` a `FM-07`).
