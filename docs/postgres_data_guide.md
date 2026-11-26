# Guia de Estrutura de Dados e Acesso — PostgreSQL Próprio (MindFlow EDW)

> **Audiência:** Agentes de IA (Antigravity) e engenheiros em sessões futuras.
> **Objetivo:** Referência autossuficiente para consultar, diagnosticar e operar os tenants que rodam em **PostgreSQL 16 próprio + PostgREST** (sem projeto Supabase dedicado), sem precisar consultar conversas anteriores.

---

## 1. Arquitetura Geral (Master Supabase + PostgreSQL Dedicado)

Na arquitetura MindFlow, o **Supabase Master** continua obrigatório para `client_configurations`, `Prompts` e `documents_fil` (Few-Shot RAG). Apenas o banco isolado do tenant é substituído por **PostgreSQL 16 próprio + PostgREST** atrás do Traefik (`/rest/v1/*` → `/*`), mantendo 100% de compatibilidade com `supabase-py` e `n8n`.

```text
┌──────────────────────────────────────────────────────────────────┐
│  SUPABASE MASTER (Central — Obrigatório)                         │
│  • client_configurations (supabase_url, supabase_service_key)    │
│  • Prompts / documents_fil                                       │
└──────────────────────────────────────────────────────────────────┘
                                 │
        ┌────────────────────────┴────────────────────────┐
        ▼                                                 ▼
┌───────────────────────────────┐         ┌───────────────────────────────┐
│  client_id: 7 (Kravi SAC)     │         │  client_id: 8 (Kravi Gestores)│
│  + Kravi Ligação              │         │  kravi-gestores-db.bkpxmb...  │
│  kravi-sac-db.bkpxmb...       │         │                               │
│  DB: kravi_sac                │         │  DB: kravi_gestores           │
└───────────────────────────────┘         └───────────────────────────────┘
```

### Mapeamento Atual de Tenants em PostgreSQL Próprio

| `client_id` | Tenant | Database (`kravi_postgres`) | Endpoint HTTPS (`supabase_url`) | Observações |
|---|---|---|---|---|
| `7` | **Kravi SAC** (+ **Kravi Ligação**) | `kravi_sac` | `https://kravi-sac-db.bkpxmb.easypanel.host` | `whatsapp_provider: helena`, `prompt_id: 38` |
| `8` | **Kravi Gestores de Contrato** | `kravi_gestores` | `https://kravi-gestores-db.bkpxmb.easypanel.host` | `whatsapp_provider: zapi`, `prompt_id: 39` |
| `5` | **Kravi Comercial** | *(Supabase legado)* | `https://ikwtgokgweoilkgkmbiq.supabase.co` | Não migrado; permanece isolado no Supabase |

---

## 2. Infraestrutura no Easypanel (`72.60.255.170`)

- **Rede Docker Swarm:** `easypanel-kravi-db` (interna) + `easypanel` (exposição Traefik nos PostgRESTs).
- **Serviços Swarm:**
  - `kravi_postgres` (`postgres:16-alpine`, `TZ=UTC`, volume persistente `kravi_postgres_data`) — **não exposto publicamente**.
  - `kravi_sac_postgrest` (`postgrest/postgrest:latest`) → conectado a `tasks.kravi_postgres:5432/kravi_sac`.
  - `kravi_gestores_postgrest` (`postgrest/postgrest:latest`) → conectado a `tasks.kravi_postgres:5432/kravi_gestores`.
- **Roteamento Traefik:** `/etc/easypanel/traefik/config/kravi_db.yml`
  - Middleware `kravi-strip-rest` (`stripPrefix: ["/rest/v1"]`), TLS `letsencrypt`, apontando para `http://tasks.kravi_sac_postgrest:3000` e `http://tasks.kravi_gestores_postgrest:3000`.
- **Roles no Postgres:** `authenticator` (login do PostgREST), `service_role` (`BYPASSRLS`, acesso total), `anon` (`SELECT`).

---

## 3. Como Acessar o PostgreSQL em Novas Sessões

### Opção 1: Via `supabase-py` / PostgREST (Padrão para queries e verificações)
Use as credenciais da tabela `client_configurations` no Supabase Master (ou o arquivo local `scratch/kravi_pg_setup.json` quando disponível):

```python
import os
from dotenv import load_dotenv
from supabase import create_client

load_dotenv()
master = create_client(os.environ["MASTER_SUPABASE_URL"], os.environ["MASTER_SUPABASE_SERVICE_KEY"])
cfg = master.table("client_configurations").select("supabase_url, supabase_service_key").eq("client_id", "7").single().execute().data

kravi_sac = create_client(cfg["supabase_url"], cfg["supabase_service_key"])
rows = kravi_sac.table("workflow_executions").select("*").order("created_at", desc=True).limit(10).execute().data
```

### Opção 2: Acesso Direto `psql` via SSH (Para DDL, índices, `VACUUM` ou diagnóstico)
Conecte-se em `72.60.255.170` (credenciais em `.env`) e execute `psql` dentro do container `kravi_postgres`:

```bash
CID=$(docker ps -q --filter name=kravi_postgres | head -n 1)
# Acessar Kravi SAC:
docker exec -it $CID psql -U postgres -d kravi_sac
# Acessar Kravi Gestores:
docker exec -it $CID psql -U postgres -d kravi_gestores
```

> [!IMPORTANT]
> Sempre que criar novas tabelas ou colunas via `psql`, execute também os grants para o PostgREST:
> `GRANT ALL ON ALL TABLES IN SCHEMA public TO service_role; GRANT ALL ON ALL SEQUENCES IN SCHEMA public TO service_role;`
> E recarregue o schema cache do PostgREST se necessário (`docker service update --force kravi_sac_postgrest`).

---

## 4. Catálogo Completo de Tabelas (`kravi_sac` e `kravi_gestores`)

Ambos os bancos possuem exatamente o mesmo schema contratual EDW + negócio:

### 4.1 Rastreabilidade EDW

| Tabela | Colunas Principais | Índices |
|---|---|---|
| **`workflow_executions`** | `id` (`uuid PK`), `workflow_name` (`varchar`), `status` (`varchar`: `PENDING`/`RUNNING`/`SUCCESS`/`FAILED`), `input_data` (`jsonb`), `output_data` (`jsonb`), `error_details` (`text`), `started_at`, `completed_at`, `created_at`, `updated_at` (`timestamptz`), `trigger_event_id` (`varchar`) | `idx_wf_exec_created (created_at DESC)`, `idx_wf_exec_status (status)` |
| **`workflow_step_executions`** | `id` (`uuid PK`), `execution_id` (`uuid FK -> workflow_executions ON DELETE CASCADE`), `step_name` (`varchar`), `status` (`varchar`), `attempt` (`integer DEFAULT 1`), `input_data` (`jsonb`), `output_data` (`jsonb`), `error_details` (`text`), `started_at`, `completed_at`, `created_at` (`timestamptz`) | `idx_wf_step_exec_id (execution_id)` |
| **`model_executions`** | `id` (`uuid PK`), `execution_id` (`uuid FK -> workflow_executions ON DELETE SET NULL`), `model_name` (`varchar`), `model_version` (`varchar`), `input_features` (`jsonb`), `prediction` (`jsonb`), `created_at` (`timestamptz`) | — |

### 4.2 Operação WhatsApp, Voz e Negócio

| Tabela | Colunas Principais (atenção a aspas em nomes especiais) | Índices |
|---|---|---|
| **`n8n_chat_histories`** | `id` (`serial PK`), `session_id` (`varchar`), `message` (`jsonb` — inclui `tool_calls` e `tool`), `created_at` (`timestamptz`) | `idx_chat_hist_session (session_id, created_at)` |
| **`Retell_calls_Mindflow`** | `id` (`bigserial PK`), `created_at` (`timestamptz`), `"Nome"`, `"Email"`, `data`, `"Numero"`, `status`, `call_id`, `call_type`, `agent_id`, `agent_version`, `agent_name`, `transcript`, `recording_url`, `disconnection_reason`, `eleven_labs_cost`, `"LLM"`, `"LLM_cost"`, `combined_cost`, `call_summary`, `"LLM_token_usage"`, `from_number`, `to_number`, `"Duracao"`, `"Marcada"`, `segmento`, `equipe` (`text`) | `idx_retell_call_id (call_id)`, `idx_retell_numero ("Numero")` |
| **`Leads_Mindflow`** | `id` (`bigserial PK`), `created_at` (`timestamptz`), `"Nome"`, `"Número"`, `"data ultima msgm"`, `"Ultima msgm (texto)"`, `"Etapa CRM"`, `"Reunião Marcada"`, `"Fechou"`, `"CRM_Card_ID"`, `"Email"`, `causa_raiz`, `transcricao`, `drop_state` (`text`) | — |
| **`agendamentos`** | `id` (`uuid PK`), `created_at` (`timestamptz`), `nome`, `email`, `numero`, `canal`, `data_agendamento` (`timestamptz`), `status`, `detalhes`, `google_event_id`, `calendar_id`, `execution_id` (`uuid`), `agent_id` (`text`) | `idx_agend_numero (numero)` |
| **`Blacklist_Mindflow`** | `id` (`bigserial PK`), `created_at` (`timestamptz`), `"Número"` (`text`) | — |
| **`Blacklist_Email`** | `id` (`bigserial PK`), `created_at` (`timestamptz`), `"Email"` (`text`) | — |
| **`Buffer`** | `id` (`bigserial PK`), `created_at` (`timestamptz`), `"Número"` (`text`), `"Mensagem"` (`text`) | — |

---

## 5. Regras Críticas de Operação

1. **Timezones:** Persistir sempre em **UTC (`ISO 8601`)**; lógica de negócio em `America/Sao_Paulo`.
2. **Telefones:** Sempre formato E.164 com `+` (ex: `+5548996027108`).
3. **Cache em Memória dos Microserviços:** `whatsapp_general_worker` e `hub_hub-backend` mantêm cache em memória da `client_configurations`. Ao alterar `supabase_url` ou chaves no Master, reinicie os serviços afetados (`docker service update --force <servico>`) e, no `hub_hub-backend`, remova o SQLite local (`/app/data/clients/client_<id>.db`) antes de rodar `POST /api/etl/run`.
4. **Rollback:** O snapshot das credenciais originais do Supabase para `client_id: 7` e `8` está em `scratch/kravi_pg_setup.json`.
