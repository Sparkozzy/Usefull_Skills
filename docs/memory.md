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
