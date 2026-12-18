---
name: mindflow-services
description: Documentação técnica detalhada dos microserviços da arquitetura MindFlow (pre_call_processing, post_call_processing, hub_backend, schedule_service, whatsapp_general, call_predict, prompt_ops, mindflow_sentinel) e serviços n8n customizáveis (Webhook Ligação, Retentativa Mindflow). Use esta skill sempre que precisar consultar endpoints, payloads, URLs de produção, workflows, observabilidade/alertas, regras de negócio, banco de dados ou integrar novos fluxos aos microserviços e workflows n8n.
---

# MindFlow Microservices Reference Skill

Esta skill fornece documentação exaustiva, referências de API e mapeamentos de workflows dos microserviços em Python e fluxos customizáveis em n8n que compõem o ecossistema de automação de voz, WhatsApp, inteligência preditiva, engenharia científica de prompts, agendamentos e observabilidade proativa da **MindFlow**.

---

## 🧭 Visão Geral da Arquitetura de Microserviços e Automações

A plataforma MindFlow opera com microserviços orientados a eventos (EDW) integrados via **FastAPI**, **n8n Workflows**, **Redis (ARQ Workers)**, **Supabase / PostgreSQL Multi-Tenant** e monitoramento contínuo desacoplado via **`mindflow_sentinel`**:

```mermaid
graph TD
    User["Lead / Usuário"] -->|WhatsApp| WA["whatsapp_general"]
    User -->|Ligação Atendida| Retell["Retell AI API"]
    
    Retell -->|Webhook Pós-Chamada| PCP_POST["post_call_processing"]
    PCP_POST -->|RAG Master + Agente LLM| PCP_POST
    PCP_POST -->|Decisão Ligar| PCP["pre_call_processing"]
    PCP_POST -->|Se Call_predict Ativo| CP["call_predict"]

    Trigger["Gatilho / CRM"] -->|Post Lead| CP
    CP -->|Lead Scoring & Timing Predict| PCP
    PCP -->|Chamada Retell AI| Retell
    
    WA -->|Solicita Agendamento| SS["schedule_service"]
    Retell -->|Disparo de Webhooks Analytics| Hub["hub_backend"]
    
    SS -->|Google Calendar + Meet| GCal["Google Calendar API"]
    Hub -->|ETL Diário Analytics| Dashboard["Hub Dashboard Analytics"]
    PO["prompt_ops"] -->|Quality Gate & Publicação| PromptsDB["Supabase Master (Prompts)"]
    
    Sentinel["mindflow_sentinel"] -->|Sondagem /health/ready & Tenants 120s| PCP & PCP_POST & WA & SS & CP & PO & Hub
    PCP & PCP_POST & WA & SS & CP & PO & Hub -.->|Push Erro 500 (_notify_sentinel)| Sentinel
    Sentinel -->|Alertas & Playbooks| Gmail["Gmail API (Admins Hub)"]
```

---

## 📂 Estrutura de Documentação por Microserviço e Serviço n8n

Consulte as subpastas abaixo para acessar a documentação técnica específica de cada serviço:

| Serviço / Microserviço | Base URL / Instância | Descrição Principal | Documentos |
| :--- | :--- | :--- | :--- |
| **`pre_call_processing`** | `https://call-github.bkpxmb.easypanel.host` | Processamento de chamadas individuais e em lote (CSV), higienização de dados, agendamento temporal no Redis e integração Retell AI. | [API Reference](file:///c:/Users/kaila/OneDrive/Mind_all/Usefull_Skills/.agents/Skills/mindflow-services/pre_call_processing/api_reference.md)<br>[Workflows e Arquitetura](file:///c:/Users/kaila/OneDrive/Mind_all/Usefull_Skills/.agents/Skills/mindflow-services/pre_call_processing/workflows_and_architecture.md) |
| **`post_call_processing`** | `https://post-call-processing-api.bkpxmb.easypanel.host` | Processamento assíncrono pós-chamada, RAG no Supabase Master, Agente de IA, roteamento Call_predict e retentativas via `pre_call_processing`. | [API Reference](file:///c:/Users/kaila/OneDrive/Mind_all/Usefull_Skills/.agents/Skills/mindflow-services/post_call_processing/api_reference.md)<br>[Workflows e Arquitetura](file:///c:/Users/kaila/OneDrive/Mind_all/Usefull_Skills/.agents/Skills/mindflow-services/post_call_processing/workflows_and_architecture.md) |
| **`hub_backend`** | `https://hub-backend-github.bkpxmb.easypanel.host` | API REST de Analytics Multi-Tenant, ETL automático diário (3:00 AM BRT) e consolidação de métricas de chamadas, funil e conversão. | [API Reference](file:///c:/Users/kaila/OneDrive/Mind_all/Usefull_Skills/.agents/Skills/mindflow-services/hub_backend/api_reference.md)<br>[Workflows e Arquitetura](file:///c:/Users/kaila/OneDrive/Mind_all/Usefull_Skills/.agents/Skills/mindflow-services/hub_backend/workflows_and_architecture.md) |
| **`schedule_service`** | `https://schedule-service-github.bkpxmb.easypanel.host` | Agendamento multi-tenant integrado ao Google Calendar (com Meet), verificação de horários livres, Z-API/Helena WhatsApp e servidor MCP. | [API Reference](file:///c:/Users/kaila/OneDrive/Mind_all/Usefull_Skills/.agents/Skills/mindflow-services/schedule_service/api_reference.md)<br>[Workflows e Arquitetura](file:///c:/Users/kaila/OneDrive/Mind_all/Usefull_Skills/.agents/Skills/mindflow-services/schedule_service/workflows_and_architecture.md) |
| **`whatsapp_general`** | `https://whatsapp-general-github.bkpxmb.easypanel.host` | Plataforma multi-tenant de WhatsApp com Inbound Debounce (20s), transcrição Whisper, orquestração Multi-MCP, TTS e histórico persistente. | [API Reference](file:///c:/Users/kaila/OneDrive/Mind_all/Usefull_Skills/.agents/Skills/mindflow-services/whatsapp_general/api_reference.md)<br>[Workflows e Arquitetura](file:///c:/Users/kaila/OneDrive/Mind_all/Usefull_Skills/.agents/Skills/mindflow-services/whatsapp_general/workflows_and_architecture.md) |
| **`call_predict`** | `https://call-predict-github.bkpxmb.easypanel.host` | Motor preditivo de ML (XGBoost Lead Scoring & Timing Predict) com workflow em 10 nós para qualificação e agendamento ideal de chamadas. | [API Reference](file:///c:/Users/kaila/OneDrive/Mind_all/Usefull_Skills/.agents/Skills/mindflow-services/call_predict/api_reference.md)<br>[Workflows e Arquitetura](file:///c:/Users/kaila/OneDrive/Mind_all/Usefull_Skills/.agents/Skills/mindflow-services/call_predict/workflows_and_architecture.md) |
| **`prompt_ops`** | `https://prompt-ops-prompt-ops-api.bkpxmb.easypanel.host` | Plataforma de engenharia científica de prompts (M-SPEM v2), versionamento, Arena A/B, ferramentas MCP reais, Evals e Quality Gate (> 90%). | [API Reference](file:///c:/Users/kaila/OneDrive/Mind_all/Usefull_Skills/.agents/Skills/mindflow-services/prompt_ops/api_reference.md)<br>[Workflows e Arquitetura](file:///c:/Users/kaila/OneDrive/Mind_all/Usefull_Skills/.agents/Skills/mindflow-services/prompt_ops/workflows_and_architecture.md) |
| **`mindflow_sentinel`** | `https://sentinel-sentinel-api.bkpxmb.easypanel.host` | Microserviço autônomo de observabilidade proativa (zero dependência de Redis), varredura `/health/ready` + tenants (120s), ingestão push de erros 500, playbooks e alertas Gmail API. | [API Reference](file:///c:/Users/kaila/OneDrive/Mind_all/Usefull_Skills/.agents/Skills/mindflow-services/mindflow_sentinel/api_reference.md)<br>[Workflows e Arquitetura](file:///c:/Users/kaila/OneDrive/Mind_all/Usefull_Skills/.agents/Skills/mindflow-services/mindflow_sentinel/workflows_and_architecture.md) |
| **`n8n: Webhook Ligação`** | `https://n8n-mcp-n8n.bkpxmb.easypanel.host/webhook/...` | Workflow n8n para recepção de eventos Retell, persistência imediata em `Retell_calls_Mindflow`, filtro de sentimento e agendamento de retentativas. | [Documentação do Workflow](file:///c:/Users/kaila/OneDrive/Mind_all/Usefull_Skills/.agents/Skills/mindflow-services/n8n_services/n8n_webhook_ligacao.md) |
| **`n8n: Retentativa Mindflow`** | Workflow n8n (ID: `B_AOhnNcx8fvQZusnu9N0`) | Workflow n8n de re-discagem com validação de reunião, teto de 15 tentativas, janela de horário BRT (09h-19h) e chamada Retell. | [Documentação do Workflow](file:///c:/Users/kaila/OneDrive/Mind_all/Usefull_Skills/.agents/Skills/mindflow-services/n8n_services/n8n_retentativa.md) |

---

## ⚡ Regras Globais de Qualidade, Saúde e Rastreabilidade EDW

1. **Rastreabilidade Obrigatória:**
   - Todos os serviços EDW salvam a execução mestre em `workflow_executions` com o `execution_id`.
   - Cada nó/passo individual grava em `workflow_step_executions` contendo `step_name`, `attempt` e `input_data`/`output_data`.
2. **Observabilidade e Readiness (`/health/ready` + `_notify_sentinel`):**
   - Todos os microserviços expõem `GET /health/ready` validando Redis e heartbeat do ARQ Worker (`worker:heartbeat:<service>`, TTL 90s), monitorados a cada 120s pelo `mindflow_sentinel`.
   - Exceções críticas não tratadas (`500`) na entrada das APIs notificam proativamente `POST https://sentinel-sentinel-api.bkpxmb.easypanel.host/api/v1/alerts`.
3. **Fusos Horários:**
   - **Banco de dados (Supabase/Postgres):** ISO 8601 em **UTC**.
   - **Lógica de negócios e agendamentos:** Fuso horário de **Brasília (`America/Sao_Paulo`)**.
4. **Formatação de Telefones:**
   - Sempre em formato E.164 iniciado por `+` (ex: `+5548999999999`).
5. **Contrato Crítico Cross-Service para Disparo de Ligações (`POST /webhook` do `pre_call_processing`):**
   - **URL Real (Cross-Project Easypanel):** `POST https://call-github.bkpxmb.easypanel.host/webhook` (NUNCA usar o default legado `http://pre-call-processing:8000/trigger`, que falha por DNS/404 fora da rede interna).
   - **Header Obrigatório:** `X-API-Key: <WEBHOOK_API_KEY>` (ou `mindflow_api_token` do cliente).
   - **Campos Obrigatórios no `WebhookPayload` (`main.py`):** `workflow_name` (`"pre_call_processing"`), `execution_id` (UUID string), `numero` (E.164 `+...`), `nome` (string não vazia; usar fallback `"Lead"` se ausente) e `email` (e-mail válido ou `"."` como fallback), além de `Prompt_id` / `agent_id` / `client_id`.
   - **Semântica Assíncrona (`202 Accepted`):** `202` confirma apenas gravação `PENDING` em `workflow_executions` (Supabase Master) e enqueue no Redis (`call_worker-pre-call`). Toda verificação E2E deve consultar `execution_db_id` em `workflow_executions` até `status == "SUCCESS"` **e** a gravação do webhook da Retell em `Retell_calls_Mindflow` do tenant.
