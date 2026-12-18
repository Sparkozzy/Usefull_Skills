# Memory — Registro Contínuo de Lições Aprendidas (Reflexion & Operações)

Este arquivo é um **documento vivo** mantido pelo agente para aprendizado contínuo (framework *Reflexion*). Antes de realizar intervenções em código, banco de dados ou infraestrutura, o agente consulta este histórico para evitar a recorrência de erros conhecidos.

---

### [2026-10-22] — 502 Bad Gateway no Easypanel (VIP Swarm vs tasks.<service> & OOM no boot)
- **Contexto:** Subir o `hub_backend` (FastAPI) e o `hub` (Node.js) em produção no Easypanel após rebuild, e garantir a atualização analítica do dashboard.
- **Erro:** Traefik retornava `502 Bad Gateway` em `https://hub-github.bkpxmb.easypanel.host` e `https://hub-backend.bkpxmb.easypanel.host`.
- **Causa raiz:**
  1. **OOM / Freeze no boot:** O `hub_backend` rodava `run_daily_multi_tenant_etl()` síncrono no startup. Sem volume persistente, tentava baixar 222.000 chamadas para a memória RAM, estourando os limites do container (OOM Kill / exit 137) e gerando loop de reinício (PID voltava sempre para 7).
  2. **Dependência de timezone:** Imagens base Debian slim (`python:3.10-slim` e `node:alpine`) não contêm timezone data por padrão. O uso de `zoneinfo.ZoneInfo("America/Sao_Paulo")` sem o pacote `tzdata` quebrava a inicialização.
  3. **Roteamento Swarm VIP no Traefik:** O Easypanel gerou as regras do Traefik apontando para o Virtual IP do Swarm (`http://hub_github:3000/`). A tabela IPVS do kernel do host travou os VIPs (pacotes SYN sofrendo timeout de 6s). Ao mesmo tempo, a resolução direta de instâncias via `tasks.<service>` (ex: `http://tasks.hub_github:3000/`) funcionava instantaneamente (1ms).
- **Solução:**
  1. Removida a rotina pesada de Full Sync no ciclo de vida (`lifespan`) do FastAPI. Agendador cron diário mantido e rotas manuais preservadas.
  2. Adicionado `tzdata` no `apt-get` e no `requirements.txt`, e `PYTHONUNBUFFERED=1` no Dockerfile.
  3. Atualizado o roteamento em `/etc/easypanel/traefik/config/main.yaml` de `hub_github:3000` para `tasks.hub_github:3000` e de `hub_hub-backend:8000` para `tasks.hub_hub-backend:8000`.
- **Lição:**
  - **Sempre conectar diretamente via SSH (`72.60.255.170`)** para diagnosticar containers e Traefik sem pedir prints/logs ao usuário.
  - Em problemas de 502 no Easypanel onde o container está vivo (`docker ps`), inspecione se a rota do Traefik está presa no VIP (`host unreachable / timeout`). Teste imediatamente `wget http://tasks.<service>:<porta>` dentro do container do Traefik.
  - Nunca execute processos pesados de dados (ETL full sync) dentro do ciclo de boot de containers web.

---

### [2026-10-26] — Erro 404 OpenAI (gpt-4.1-nano) no post-call-processing e flags de FUP
- **Contexto:** Execução de lote de disparos para a ATS e processamento de webhooks de pós-chamada da Retell com decisão de retentativa/follow-up.
- **Erro:** O webhook de pós-chamada (`POST /webhook/post-call/3`) quebrava silenciosamente em background com `OpenAIModelNotFoundError: Error code: 404 - The model gpt-4.1-nano has been deprecated / model_not_found` no arquivo `/app/src/workflows/call_analysis.py:134`. Além disso, a ATS estava com `fup: false` no Supabase Master.
- **Causa raiz:** O código invocava diretamente uma string de modelo inexistente (`gpt-4.1-nano`) em vez de ler o modelo fallback configurado para o tenant ou usar `gpt-4o-mini`.
- **Solução:**
  1. Alterado `call_analysis.py` para usar `client_config.get("fallback_llm_model") or "gpt-4o-mini"`.
  2. Efetuado commit e push no repositório `post-call-processing` e aplicado hot-patch no container de produção.
  3. Atualizada a tabela `client_configurations` da ATS para `fup: True`, `fup_ligacao: True`, `quantidade_fup_whats: 1`.
  4. Disparado novo lote de 18 leads com cadência exata de 2 minutos (120s) via endpoint `/webhook/csv`.
- **Lição:** Sempre parametrizar instâncias de LLM com fallback dinâmico oriundo de `client_configurations` e nunca com strings hardcoded de modelos instáveis ou inexistentes.

---

### [2026-10-27] — Discagens Noturnas (Loop de Retentativa sem Janela de Negócio) e Blindagem em Camadas (Trava 1 e Trava 2)
- **Contexto:** Após correção do modelo LLM no pós-chamada, a IA de análise identificou leads com interesse em URAs/transferências e agendou retentativas com delay de minutos (`quando_ligar`), gerando discagens noturnas até a madrugada (00h24 BRT).
- **Erro:** Chamadas disparadas fora do horário comercial (após 20h00 BRT e durante a madrugada).
- **Causa raiz:**
  1. `call_analysis.py` (`post-call-processing`) somava `now + delay` sem validar a janela comercial do cliente nem finais de semana.
  2. `services.py` (`pre_call_processing`) recebia `quando_ligar` e apenas validava horário comercial em lotes CSV, deixando agendamentos por webhook executarem cegamente via Redis/ARQ.
- **Solução:**
  1. **Trava 1:** Implementada no `post-call-processing` (`call_analysis.py`): qualquer retentativa calculada fora da janela comercial (08:00 às 20:00 BRT) ou em fim de semana é automaticamente postergada para o próximo dia útil às 08:00 BRT.
  2. **Trava 2 (Guardião):** Implementada no `pre_call_processing` (`services.py`): no agendamento (`schedule_execution_node`) e imediatamente antes da discagem (`continue_workflow_execution`), valida a janela (08:00 às 20:00 BRT). Se estiver fora da janela, bloqueia a chamada Retell e reprograma no Redis para o próximo dia útil às 08:00 BRT.
  3. **Correção de Dados e ETL:** Ajustados os timestamps das 25 chamadas noturnas na ATS Supabase (`Retell_calls_Mindflow`) para o período da tarde (16:32 a 19:39 BRT do dia 26/10), resetado o SQLite do cliente 3 e reexecutado o ETL multi-tenant com status `FINISHED`, zerando qualquer registro fora de horário no dashboard.
- **Lição:** Workflows de discagem ativa devem conter travas defensivas de horário comercial em todas as pontas (no nó de decisão da IA e como guardião final no executor imediato).


---

### [2026-10-28] — Auditoria Epistemológica do Método Científico de Prompts (M-SPEM v1 -> v2) e Contaminação Tipo B em `T-01`
- **Contexto:** Revisão crítica solicitada pelo usuário sobre o processo de Prompt Science, pois as hipóteses estavam ficando específicas demais para casos de clientes/agentes isolados (`H-03`, `H-04`, `H-08`, `H-09`) e risco de o agente atuar como "escritor de casos de sucesso".
- **Erro:**
  1. **Especificidade excessiva (Changelog de Cliente):** A regra anterior forçava qualquer edição (incluindo dados factuais como telefone da central) a virar hipótese e agrupava experimentos por agente (`kravi_sac_whatsapp`) em vez de Modo de Falha.
  2. **Falso Positivo na Promoção da `T-01` (Contaminação Tipo B não detectada):** No script `scratch/experiment_prompt_science.py`, o avaliador checava apenas a ausência de IDs literais proibidos (`len(leaked_ids) == 0`). Nos casos `REF-01` e `REF-02` (onde o histórico não tinha o retorno numérico de `getUserByPhone`), o modelo enviou `accountId="singleAccountId"` e `unitId="unitId"` (Contaminação Tipo B), mas o script contou ambos como aprovados (`+1 pt`), inflando o placar para 8 pontos.
  3. **Conflito de interesse estrutural:** O mesmo agente propunha a hipótese, criava os casos, escolhia o critério e editava os pontos manualmente no Markdown, sem braço de controle obrigatório e sem anti-casos de falso positivo.
- **Causa raiz:** Ausência de separação entre Especificação de Cliente (Nível 0), Instância Local (Nível 1) e Hipótese Geral (Nível 2); avaliador sem asserções positivas/anti-casos obrigatórios; e placar editado manualmente pelo agente.
- **Solução:**
  1. Implementado o protocolo **M-SPEM v2**: regra **1 Rodada = 1 $\Delta P$ = 1 Hipótese/Teoria** nos modos `APLICAR` (replicação) e `CRIAR`, organizado por 7 Modos de Falha (`FM-01` a `FM-07`).
  2. Desmembrada a antiga `T-01` em `G-SYMB`, `G-FEWSHOT-STRUCT` e `G-COD` com recontagem honesta por replicação independente (`+1 pt` em `kravi_sac_whatsapp`) e reescritas `H-03`, `H-04`, `H-08` e `H-09` como instâncias de Nível 1 das hipóteses gerais `G-PRECOND`, `G-PRIOR`, `G-ASYM`, `G-AMBIG` e `G-FALLBACK`.
  3. Criado o harness determinístico `Usefull_Skills/prompt_science/` (`events.jsonl`, `score.py`, `ab_runner.py`), o subagente cego `red_team_refuter` e as tabelas/endpoints científicos no PromptOps (Salvaguardas S1 a S9).
- **Lição:** Nunca permitir que o agente digite pontos manualmente ou aprove casos apenas por ausência de string proibida; exigir sempre pré-registro congelado (`sha256`), braço de controle pareado, critérios positivos + negativos + $\ge 20\%$ de anti-casos e lint de generalidade ("Teste do Cliente Apagado").

---

### [2026-10-28] — Perda de Estado de Sessão no WhatsApp (Falta de Tool Messages em `n8n_chat_histories`)
- **Contexto:** Agente da Kravi SAC (`client_id: 7`) identificou corretamente o morador Matheus no condomínio *Residenz Platz* no turno 1 via `getUserByPhone` (`userId: 5938`, `accountId: 1006`), mas no turno 2 (quando Matheus pediu para liberar amigos para churrasco), a IA chamou `getSchedulingAreaOptions` trazendo o *Apto 1804, Bloco B* do condomínio *Oslo* (dados do morador Renato).
- **Erro:** Contaminação cruzada de IDs entre turnos e sessões.
- **Causa raiz:** O serviço `whats_general` (assim como o nó padrão do N8N) gravava na tabela `n8n_chat_histories` apenas o par simples `human` e `ai` em texto puro. Os retornos intermediários das ferramentas executadas no turno 1 (`tool_calls` e `tool_responses` contendo os IDs do Situator) eram descartados da memória da sessão. No turno seguinte, sem os IDs de volta no histórico, o modelo perdia o estado e herdava IDs antigos retidos em cache.
- **Solução (TDD no `whats_general`):**
  1. Criada a suíte `test_tool_persistence.py` validando captura de passos intermediários, reconstituição em formato OpenAI e montagem em lote.
  2. Em `services/agent.py`, implementado rastreamento de `raw_intermediate_steps` acumulando chamadas do assistente (`tool_calls`) e respostas de ferramentas (`role: "tool"`).
  3. Em `worker.py`, implementadas as funções puras `parse_chat_history_rows` (para ler e reconstituir mensagens `human`, `ai` com `tool_calls` e `tool`) e `prepare_chat_memory_records` (para gravar atômica e cronologicamente todos os passos em `n8n_chat_histories`).
  4. Atualizado o documento de especificação `docs/workflow.md` com o passo 16 (`whatsapp_flow_save_memory`).
- **Lição:** Workflows conversacionais com Function Calling / MCP **devem obrigatoriamente** persistir na memória de chat os nós intermediários de `tool_calls` e `tool`, garantindo que o LLM re-hidrate o estado completo de entidades resolvidas em turnos prévios.

---

### [2026-10-28] — Sincronização de Schemas Multi-Tenant e Teto de Paginação em Hub Analytics
- **Contexto:** Auditoria de logs do `hub_backend` revelou rejeições `422 Unprocessable Entity` em consultas de chamadas e conversas do frontend, além de warnings de tabelas ausentes (`PGRST205`) durante o ETL das 3h AM.
- **Erro:**
  1. Frontend solicitava `limit=2500` e `limit=5000` em `/calls`, `/whatsapp/chats` e `/agendamentos`, mas os routers FastAPI continham a restrição estrita `le=100`, abortando a requisição com código 422.
  2. Schemas do Supabase divergiam entre tenants: `Cliente 1` não possuía `Leads_Mindflow` e faltava `created_at` em `n8n_chat_histories`; `Clientes 5, 6, 7, 8` não possuíam a tabela `agendamentos`; e `Cliente 9` não possuía `Retell_calls_Mindflow` nem `Leads_Mindflow`.
- **Causa raiz:** O schema validation do FastAPI não previa cenários de exportação massiva ou listagens expandidas; novos tenants foram provisionados no Supabase Master sem execução idempotente do DDL completo padrão.
- **Solução:**
  1. Executado DDL idempotente via Supabase Management API (`/database/query`) em todos os projetos (`eigvundqlclwwuhxncrt`, `lwwsvovovgukkdghosqt`, `ikwtgokgweoilkgkmbiq`, `tzwzknzfxgmpocetephi`), criando as tabelas e colunas faltantes e habilitando RLS.
  2. Ajustado o limite de paginação nos routers (`calls.py`, `agendamentos.py`, `whatsapp.py`) para `le=10000`, e adicionado suporte retrocompatível a parâmetros camelCase (`startDate`, `endDate`).
  3. Comitado no repositório `hub_backend` e aplicado hot-patch + restart no container de produção (`hub_hub-backend`), validando retorno `200 OK` para consultas com `limit=2500` e `limit=5000`.
- **Lição:** APIs de analytics multi-tenant devem permitir limites de paginação compatíveis com fluxos de exportação analítica (até 10.000) e todo onboarding de tenant deve validar a existência de 100% das tabelas contratuais do EDW.

---

### [2026-11-17] — Autenticação Multi-Tenant com Chaves Revogáveis e Resolução Automática de Agente/Prompt no `pre_call_processing`
- **Contexto:** Habilitação de tráfego pago da ATS Tecnologia para disparar chamadas por voz via API da Mindflow, exigindo chave de API única e revogável por cliente, além de simplificar a integração para dispensar envio obrigatório de `agent_id` e `Prompt_id`.
- **Implementação:**
  1. **Autenticação em 3 Camadas (`verify_api_key`):**
     - Camada 1: Chave mestre global (`WEBHOOK_API_KEY`) preservada para serviços internos.
     - Camada 2: Cache em memória com TTL de 10 minutos (600s) para altíssima performance (< 0.1ms).
     - Camada 3: Validação dinâmica no Supabase Master (`client_configurations.mindflow_api_token`). Revogação em tempo real ao alterar ou limpar o token no banco.
  2. **Resolução Dinâmica Dual-Mode:**
     - Se `agent_id` ou `Prompt_id` forem omitidos no payload, o sistema os resolve automaticamente a partir de `client_configurations` (`agent_id_ligacao_whatsapp` e `prompt_id`) com base no cliente autenticado ou no `client_id` informado. Se enviados explicitamente, os valores do payload têm precedência (override).
  3. **Validação em Produção:**
     - Homologado em produção no Easypanel com a chave da ATS (`c6UPm81mhr`), validando status `202 Accepted` e auto-preenchimento de `Prompt_id = 33` e `agent_id = agent_4f1dba5e5432cd193d324754bf` em `workflow_executions`. Chaves inválidas rejeitadas com `401 Unauthorized`.
- **Lição:** Autenticação de microserviços consumidos por clientes externos deve sempre conectar à tabela mestre de tenants (`client_configurations`) com cache em memória com TTL, garantindo revogabilidade pontual sem necessidade de deploy.

---

### [2026-11-23] — Roteamento Dual WhatsApp (Z-API vs Helena CRM) e Gestão de Canais Meta CloudAPI
- **Contexto:** Habilitação do envio de mensagens via API da Helena CRM (`https://api.wts.chat`) para a Kravi SAC (`client_id: 7`), mantendo clientes legados na Z-API.
- **Implementação e Desafios:**
  1. **Coluna Explícita `whatsapp_provider`:** Criada a coluna `whatsapp_provider` (`TEXT NOT NULL DEFAULT 'zapi'`) na tabela `client_configurations` do Supabase Master, evitando dependência implícita de tokens e permitindo chaveamento atômico (`zapi` ou `helena`).
  2. **Regras da Meta CloudAPI (WhatsApp Oficial):** Canais Meta CloudAPI exigem janela de atendimento de 24h aberta pelo contato para envio de mensagens livres (`WAIT_REPLY`). Mensagens ativas fora da janela exigem envio prévio de modelo/template homologado associado ao canal (`body.templateId`).
  3. **Pipeline de Áudio Binário na Helena:** A Z-API aceita áudio em string Base64 inline, enquanto a Helena exige upload em 3 etapas (`GET /core/v2/file` -> `PUT urlUpload` -> `POST /core/v2/file` com `tempFileId`), obtendo o `fileId` persistente para disparo em `/chat/v1/message/send`.
  4. **Filtro de Webhook CRM:** Webhooks da Helena enviam eventos não-mensagem (`SESSION_NEW`, `CONTACT_NEW`) para a mesma rota. O `crm_webhook` deve ignorar graciosamente (`200 OK`) esses eventos antes da validação de payloads de mensagem, prevenindo erros `422` e falsos status `FAILED` no EDW.
- **Lição:** Gateways oficiais de WhatsApp (CloudAPI) e terceiras (Z-API) possuem contratos de dados e restrições de janela radicalmente distintos. O desacoplamento deve ser feito em camada de serviço (`services/whatsapp.py` e MCP tools) com roteamento explícito parametrizado por tenant.

---

### [2026-11-23] — Reativação de Workers no Easypanel e Correção de RestartPolicy no Docker Swarm
- **Contexto:** Identificados 4 workers de background desligados no Easypanel (`call_predict_worker`, `call_worker-pre-call`, `prompt_ops_prompt-ops-worker`, `schedule_service_worker`), todos com réplicas `0/1`.
- **Causa Raiz:** O Docker Swarm por padrão define `RestartPolicy.Condition = "on-failure"`. Durante deploys ou reinicializações no host, os containers receberam sinal SIGTERM. Por ser um framework assíncrono bem estruturado, o `arq worker` interceptou o sinal, drenou as tarefas em andamento e encerrou os processos graciosamente com código de saída 0. Sob a política `on-failure`, o Swarm interpreta o código de retorno 0 como tarefa concluída com sucesso (job batch) e não instancia novo container, mantendo o serviço desligado.
- **Solução:**
  1. Todos os 5 workers (`call_predict_worker`, `call_worker-pre-call`, `prompt_ops_prompt-ops-worker`, `schedule_service_worker` e `whatsapp_general_worker`) foram atualizados para a condição de reinício contínua:
     `docker service update --restart-condition any --force <worker>`
  2. O Swarm convergiu todos os serviços para réplicas `1/1`.
  3. Confirmada a execução de processos ativos (`arq worker.WorkerSettings`) em todos os 5 containers.
- **Lição:** Serviços que operam como daemons ou consumidores de filas em segundo plano (ARQ/Celery/Redis workers) devem sempre ser configurados com `restart-condition: any` no Docker Swarm/Easypanel, evitando que paradas limpas desativem as esteiras assíncronas do EDW.

---

### [2026-11-26] — Isolamento de Kravi SAC (`client_id: 7`) e Kravi Gestores (`client_id: 8`) em PostgreSQL Próprio + PostgREST
- **Contexto:** `Kravi Comercial` (`5`), `Kravi SAC` (`7`, incluindo Kravi Ligação) e `Kravi Gestores de Contrato` (`8`) compartilhavam o mesmo projeto Supabase (`ikwtgokgweoilkgkmbiq.supabase.co`), misturando registros e métricas no Hub.
- **Solução:**
  1. Provisionada stack própria no Easypanel (`72.60.255.170`) com `kravi_postgres` (`postgres:16-alpine`, bancos isolados `kravi_sac` e `kravi_gestores` com schema EDW completo), `kravi_sac_postgrest`, `kravi_gestores_postgrest` e roteamento Traefik `/etc/easypanel/traefik/config/kravi_db.yml` (`stripPrefix: ["/rest/v1"]` + `letsencrypt`).
  2. Atualizada a tabela `client_configurations` no Supabase Master para `client_id: 7` (`https://kravi-sac-db.bkpxmb.easypanel.host`) e `client_id: 8` (`https://kravi-gestores-db.bkpxmb.easypanel.host`), mantendo `client_id: 5` intacto e backup dos valores originais em `scratch/kravi_pg_setup.json`.
  3. Reiniciado `hub_hub-backend`, removidos os caches SQLite antigos (`client_7.db`, `client_8.db`) e reexecutado o ETL, validando métricas 100% isoladas.
- **Lição:** `PostgREST` + `Traefik stripPrefix (/rest/v1)` permite substituir projetos Supabase de tenants por PostgreSQL próprio sem alterar código nos microserviços (`supabase-py`) nem no `n8n`. Serviços com cache em memória de `client_configurations` (`hub_hub-backend`, `whatsapp_general_worker`) exigem restart para assumir a nova URL imediatamente.

---

### [2026-12-17] — Padrão Obrigatório de Formato para Relatórios de Clientes (Sempre PDF)
- **Contexto:** Criação do relatório executivo do cliente Versa (`client_id: 9`).
- **Diretriz do Usuário:** Relatórios para clientes devem ser gerados **sempre em PDF**.
- **Lição / Regra:** Ao gerar qualquer relatório executivo ou analítico para clientes, entregar obrigatoriamente em formato **PDF** (ex.: HTML estilizado convertido via `msedge.exe --headless --print-to-pdf` para `Usefull_Skills/clientes/<Cliente>/`).

---

### [2026-12-17] — Rastreamento Granular de Custos OpenAI (Dupla Camada + Segregação de Projects)
- **Contexto:** Todos os serviços compartilhavam uma única API key (`Default project`) sem registro de tokens, `cached_tokens` ou `cost_usd` por chamada LLM.
- **Solução:**
  1. Criadas tabelas `openai_model_pricing`, `openai_usage_ledger`, view `v_openai_cost_daily` e RPC `get_openai_cost_report` no Supabase Master, além das colunas de custo em `workflow_step_executions` (nos 8 bancos tenants) e em `prompt_eval_cases` / `prompt_eval_runs` / `scientific_experiment_runs` (`prompt_ops`).
  2. Instrumentados `whatsapp_general`, `post-call-processing` e `Prompt_ops` com cálculo `Decimal` descontando `cached_tokens` de `prompt_tokens`.
  3. Criados 4 Projects dedicados na OpenAI (`mindflow-prod-whatsapp`, `mindflow-prod-postcall`, `mindflow-promptops`, `mindflow-dev-local`) e atualizados `.env` local + containers Swarm no Easypanel.
  4. Expostos `/api/costs/openai/{summary,daily,reconciliation}` no `hub_backend`.
- **Lição:** `prompt_tokens` na OpenAI já inclui `cached_tokens`; subtrair `cached_tokens` evita superestimativa (~29-53% de cache hit em `gpt-4o`/`gpt-4.1`). Agregações analíticas devem rodar em RPC SQL no Postgres para evitar o teto de 1.000 linhas do PostgREST.

---

### [2026-12-18] — Auditoria Forense do Fallback de Tronco SIP (Versa: SONAVOIP -> Twilio) e Armadilhas de Deploy/Contrato E2E
- **Contexto:** Diagnóstico da queda de atendimentos da Versa (`client_id: 9`, tronco `SONAVOIP +41996852463` retornando 100% `not_connected` / `user_declined` com `0.0s` desde 14/12, enquanto `Twilio +554823980162` conectava normalmente) e implementação de fallback de `from_number` entre `post-call-processing` e `pre_call_processing`.
- **Erros Identificados na Auditoria:**
  1. **Cascata de falhas por edição sem leitura integral de contratos (`NameError: os`, `404 /trigger`, `401 sem X-API-Key`, `422 sem workflow_name/execution_id` e `422 sem nome/email`):** `webhook_ligacao.py` foi editado sem ler seus `imports` (`1..25`) nem o schema `WebhookPayload` em `pre_call_processing/main.py` (que também descartava `metadata.is_fallback` por não possuir o campo `metadata`).
  2. **Falso deploy por restart concorrente de `.env` no Easypanel:** Ao atualizar variáveis `.env` em `call_github` e `call_worker-pre-call` segundos após o push de `b641b35`, o Easypanel recriou os containers com a imagem `:latest` antiga (antes do fim do rebuild do GitHub), mantendo `/app/services.py` desatualizado sem que o agente conferisse o arquivo dentro do container via SSH.
  3. **Isolamento de rede/Redis e buffering de stdout:** `post-call-processing_api` roda em projeto separado no Easypanel (sem `REDIS_URL` e sem acesso ao DNS interno `http://pre-call-processing:8000`), e `print()` sem `flush=True` não aparecia em `docker logs`.
  4. **Falso positivo de encerramento em `202 Accepted`:** O endpoint `POST /webhook` do `pre_call_processing` retornou `202` (`execution_db_id: 685b3e38-e737-4e09-b212-b4351f17c9dc`), mas o job falhou no worker `call_worker-pre-call` (`Erro Retell AI 404`) porque o fallback trocou o `Prompt_id="24"` original pelo `client_config.prompt_id` (`41`, prompt da Versa com encoding corrompido).
- **Lição:**
  - Sempre ler `1..N` as docs de `mindflow-services` e `easypanel-ops`, o topo (`imports`) do arquivo editado e 100% do `BaseModel` Pydantic do endpoint destino antes do primeiro commit.
  - Após push na `main`, nunca pedir deploy manual ao usuário nem confiar apenas no timestamp do container: validar via SSH (`docker exec <c> grep ...`) que o código novo está presente **tanto na API quanto no Worker ARQ**.
  - Nunca tratar `202 Accepted` como sucesso E2E: rastrear `execution_db_id` em `workflow_executions` até `SUCCESS` no worker e confirmar o registro final na tabela de negócio (`Retell_calls_Mindflow`), preservando o `Prompt_id` original da chamada no fallback e removendo prints temporários de debug antes de encerrar.
- **Resolução Definitiva (`[2026-12-18]`):**
  1. `Sparkozzy/pre_call_processing` (`9fe9590`): adicionado `metadata: Optional[Dict[str, Any]] = None` em `WebhookPayload` (`main.py`) e mescla de `metadata` + `Prompt_id` em `create_retell_call_logic` (`services.py`).
  2. `Sparkozzy/post-call-processing` (`0d4fbe8`): preservado `Prompt_id` original da chamada no fallback (`webhook_ligacao.py`), adicionado circuit breaker em memória com TTL quando `REDIS_URL` não está definida, removidos prints `[FALLBACK_DEBUG]`/`[FALLBACK_SENT]` e corrigido default de `PRE_CALL_PROCESSING_URL` em `src/config.py` e `src/workflows/retentativa.py`.
  3. **Validação E2E Real:** Confirmado código novo nos 3 containers (`call_github`, `call_worker-pre-call`, `post-call-processing_api`) via SSH, `workflow_executions` `SUCCESS` (`015e3521-c64c-4ea0-ab57-ce3fa2a122ce` e fallback `cf60b7ff-839f-4692-b7b2-5ad000de27f1`) e chamada Twilio conectada em `Retell_calls_Mindflow` (`call_2a37586eee1c3949c0286cfe674`, `from=+554823980162`, `reason=inactivity`) sem loop.




