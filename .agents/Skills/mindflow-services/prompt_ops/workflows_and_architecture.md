# PromptOps — Workflows, Arquitetura e Engenharia

O **PromptOps** é a plataforma de governança, testes e deploy contínuo de prompts da MindFlow. Ele elimina a edição manual e desprotegida de prompts no banco de dados de produção através de um fluxo estruturado com versionamento, Arena A/B, execução real de servidores MCP e Quality Gate rigoroso (> 90%).

---

## 🏗️ Arquitetura do Sistema

```mermaid
graph TD
    UI[Hub Frontend / PromptOps Web UI] -->|REST API| API[PromptOps FastAPI]
    
    API -->|Leitura e Snapshots| SupaMaster[(Supabase Master: Tabela Prompts)]
    API -->|Versionamento e Evals Logs| DedicatedDB[(PostgreSQL Dedicado: PromptOps)]
    API -->|Descoberta MCP| SupaClients[(Supabase: client_configurations)]
    
    API -->|SSE / Tool Calling| MCPSched[MCP: schedule_service]
    API -->|SSE / Tool Calling| MCPKravi[MCP: n8n-mcp-kravi]
    
    API -->|Inferência Modelo & Tools| OpenAI[OpenAI API: gpt-4o]
    API -->|LLM Juiz Imparcial| Judge[OpenAI API: LLM Judge]
    
    API -->|Quality Gate >= 90%| Deploy[Deploy Seguro: UPDATE Prompts]
    Deploy --> SupaMaster
```

---

## 🔄 Fluxo Operacional (End-to-End)

1. **Seleção de Prompt & Canal (Opção B):**
   - No dropdown principal do Hub, o usuário seleciona o cliente e canal desejado (ex: `Mindflow — 💬 WhatsApp` ou `ATS — 📞 Ligação / Voz`).
   - A API busca os dados diretamente na coluna oficial da tabela `Prompts` no Supabase Master:
     - `Prompt_Text` para **WhatsApp**.
     - `"Ligação/txt"` para **Ligação / Voz**.
     - `prompt_fup` para **Follow-Up**.
     - `"Prompt Insta"` para **Instagram**.
   - É criado automaticamente um snapshot no banco dedicado (`prod-<canal>-1`).

2. **Criação de Drafts e Edição Assistida:**
   - O engenheiro de prompt cria um novo draft (`v1.x.0-draft`) no Editor ou utiliza o Gerador de Prompts com IA (`POST /generator/suggest`), que gera sugestões automáticas e um diff visual unificado no formato Git.

3. **Arena A/B (Execução Concorrente com Ferramentas MCP Reais):**
   - O engenheiro testa a nova versão lado a lado com a versão em produção.
   - O PromptOps consulta a tabela `client_configurations` para obter os `mcp_urls` do cliente.
   - Conecta aos servidores via SSE oficial (`mcp.client.sse.sse_client` com `mcp==1.27.2`).
   - As ferramentas reais (`check_availability`, `getUserByPhone`, `make_phone_call`, etc.) são executadas e os resultados retornados são injetados no histórico para o modelo formular a resposta final.
   - Todos os inputs, outputs e latências das tools são auditados na tabela `tool_execution_logs` e exibidos interativamente na Arena A/B com visualizador expansível de payload de entrada/saída, status e latência em tempo real.

4. **Bateria de Avaliações (Evals) & Quality Gate:**
   - A versão é submetida a uma bateria de casos de teste automatizados (cenários de atendimento, objeções reais, ativação mandatória de tools e testes adversariais de refutação).
   - O **LLM Juiz** avalia de forma estrita e determinística:
     - Se o caso exigia uma ferramenta específica (ex: `check_availability` ou `getUserByPhone`) e ela não foi chamada ou foi chamada incorretamente, o caso é **automaticamente reprovado**.
     - **Detector de Contaminação:** Se os argumentos da tool vazarem IDs literais antigos (Contaminação Tipo A) ou strings de placeholders simbólicos não resolvidos (Contaminação Tipo B), o caso é reprovado deterministicamente.
     - A resposta gerada é validada contra a rubrica de critérios esperados.
   - É calculado o índice de aprovação (`approval_rate`):
     - **Score >= 90%:** Versão recebe o status `approved` e o botão **Publicar em Produção** é liberado, desde que 100% dos testes de refutação passem sem contaminação.
     - **Score < 90%:** O deploy é **bloqueado**. O engenheiro deve ajustar o prompt e reexecutar a bateria.

5. **Deploy Atômico e Sincronização em Produção:**
   - Ao acionar `POST /api/v1/prompts/publish`:
     - A API atualiza o texto do prompt na coluna correspondente da linha existente na tabela `Prompts` do Supabase Master (`Prompt_Text`, `"Ligação/txt"`, `prompt_fup`, `"Prompt Insta"`).
     - **Sincronização de Modelo e Temperatura:** Atualiza automaticamente os parâmetros `llm_model` e `llm_temperature` correspondentes na tabela `client_configurations` do Supabase Master para o cliente, garantindo que o `whatsapp_general` e demais serviços executem em produção com a mesma LLM e hiperparâmetros validados na suite de evals.
     - **Auditoria & Tracing:** Registra o e-mail do autor responsável pela promoção em produção.

---

## 🔍 Tracing de Autoria e Auditoria de Ações

Para garantir compliance operacional e evitar alterações fantasmas em prompts e datasets:
1. **Prompts e Versões:** Todo draft criado (`POST /api/v1/prompts/versions`) e toda promoção a produção (`POST /api/v1/prompts/publish`) exige e persiste `author_email`.
2. **Datasets de Evals:**
   - Criação (`POST /api/v1/evals/datasets`): obrigatoriedade do campo `created_by` (e-mail do engenheiro/usuário).
   - Edição (`PUT /api/v1/evals/datasets/{id}`): obrigatoriedade do campo `updated_by` e timestamp de alteração.
   - Exclusão (`DELETE /api/v1/evals/datasets/{id}`): soft-delete com preenchimento obrigatório de `deleted_by` e `deleted_at`.

---

## 🛠️ Conexão e Regras com Servidores MCP

| Servidor MCP | Endpoint SSE | Ferramentas Ativas | Clientes Principais |
| :--- | :--- | :--- | :--- |
| **Schedule Service** | `https://schedule-service-github.bkpxmb.easypanel.host/sse` | `check_availability`, `schedule_appointment`, `make_phone_call`, `send_whatsapp_message` | Mindflow, ATS, Kravi Comercial, My Gain |
| **Kravi MCP (n8n)** | `https://n8n-mcp.mindflow-ia.com/mcp/mcp-kravi-iatize` | `getUserByPhone`, `getUserByCPF`, `getUserByEmail`, `loadSituatorAccounts` | Kravi SAC, Kravi Gestores de Contratos |
| **PromptOps Context MCP** | `https://prompt-ops-prompt-ops-api.bkpxmb.easypanel.host/mcp/sse` | `search_rag_prompt_blocks`, `inspect_client_supabase_attendance`, `get_arena_and_evals_context`, `inspect_client_mcp_schemas`, `read_mindflow_engineering_docs` | Agente Gerador PromptOps & Antigravity |

- **Header de Autenticação:** `Authorization: Bearer mf_sk_2026_pre_call_xK9v3Qm7bR4wT1nZ`.
- **Regra de Transporte:** Os servidores rejeitam chamadas HTTP POST diretas sem handshake SSE (HTTP 406). O consumo deve sempre utilizar o protocolo oficial SSE com stream bidirecional.

---

## 🧠 RAG Parent-Child & Exclusão Automática (`ON DELETE CASCADE`)

1. **Escopo Estrito de Indexação:** Apenas prompts de **clientes ativos** (`client_configurations`) e de **Treinamento de SDR** (`32` e `67`) são indexados em `rag_parent_prompts` e `rag_child_chunks` no PostgreSQL dedicado do PromptOps.
2. **Zero Polling no Supabase:** A atualização ocorre de forma **100% Event-Driven** durante o deploy em `POST /api/v1/prompts/publish`.
3. **Substituição Atômica sem Obsoletos:** Quando um prompt `(prompt_id, channel)` é publicado, o registro anterior em `rag_parent_prompts` é removido e o `ON DELETE CASCADE` expurga instantaneamente todos os seus *child chunks* antigos antes de inserir os novos blocos e embeddings (`text-embedding-3-small`).

---

## ⏱️ Injeção Dinâmica de Variáveis de Data e Horário Atual em Todas as Execuções

Em todas as execuções de todos os agentes (Arena A/B, Evals em lote e inferência de turnos), o PromptOps injeta automaticamente variáveis canônicas de data e horário atual no fuso horário de Brasília (UTC-3):
- **Chaves Suportadas:** `{data_atual}`, `{hora_atual}`, `{horario_atual}`, `{data_hora_atual}`, `{data_atual_iso}`, `{dia_da_semana}`, `{now}`, `{{$now}}`, `{current_date}`, `{current_time}`, `{data}`, `{hora}`.
- **Injeção de Bloco Temporal:** Se o prompt não possuir placeholders explícitos ou declaração de `<date_context>` / `<informações_mutáveis>`, o motor renderizador injeta o bloco canônico `<contexto_temporal>` garantindo consciência temporal ao agente.
- **Precedência de Testes:** Casos de teste que especificam variáveis explicitamente (ex: em `EvalDataset.input_data.variables`) mantêm precedência total, preservando a reprodutibilidade científica dos evals.

---

## 🎨 Editor com Destaque de Sintaxe XML (Tema IDE Dark)

O campo de prompt no PromptOps conta com realce de sintaxe nativo sincronizado pixel a pixel com a digitação do usuário e as alterações em tempo real do Copilot:
- **Tags XML (`<tag>` e `</tag>`):** Azul vibrante (`#38BDF8`) com pontuações em cinza ardósia (`#64748B`).
- **Atributos (`id=`, `tipo=`):** Dourado / âmbar (`#FBBF24`).
- **Valores de Atributos (`"1.0"`, `'ativo'`):** Verde esmeralda (`#4ADE80`).
- **Comentários (`<!-- ... -->`):** Cinza ardósia itálico (`#64748B`).
- **Variáveis de Prompt (`{data_atual_iso}`, `{{now}}`):** Destaque em fuchsia / rose (`#FB7185`).
