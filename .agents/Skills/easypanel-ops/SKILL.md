---
name: easypanel-ops
description: "Guia operacional, verificação de deploy automático e troubleshooting do servidor de produção Easypanel (72.60.255.170). Use SEMPRE que planejar variáveis/redes entre microserviços, monitorar deploys automáticos após push na main (API + Worker), inspecionar logs/env de containers Docker Swarm ou diagnosticar 502 Bad Gateway e rotas Traefik via SSH."
---

# Easypanel & Server Ops (Documento Vivo de Produção)

Este documento é a **referência operacional oficial** para gerenciamento, monitoramento e troubleshooting de infraestrutura da MindFlow no servidor de produção Easypanel. 

> [!IMPORTANT]
> **ESTE É UM DOCUMENTO VIVO:** Toda vez que um novo problema de infraestrutura, comportamento anômalo do Docker/Traefik ou solução for descoberto, o agente deve **obrigatoriamente atualizar este documento** na seção *"Catálogo de Erros e Soluções Conhecidas"*.

---

## 🚀 1. Regra de Autonomia Imediata (Zero Friction)

Sempre que você fizer push na `main` de qualquer repositório MindFlow, investigar falhas de integração E2E ou quando o usuário reportar problemas em produção (*"está dando bad gateway"*, *"o backend caiu"*, *"rebuild falhou"*, *"não atualiza"*):

1. **NÃO peça logs, prints, telas nem redeploy manual de código ao usuário.** Todos os repositórios oficiais possuem deploy automático configurado no Easypanel a partir de commits na branch `main`.
2. O agente tem acesso SSH direto configurado no `.env` do workspace.
3. Consulte o panorama em tempo real no **`mindflow_sentinel`** (`GET https://sentinel-sentinel-api.bkpxmb.easypanel.host/api/v1/status` e `/api/v1/alerts` com header `x-api-key: <WEBHOOK_API_KEY>`) e conecte-se imediatamente via SSH (`72.60.255.170`) ou execute o script auxiliar [`scripts/check_server_health.py`](file:///c:/Users/kaila/OneDrive/Mind_all/Usefull_Skills/.agents/Skills/easypanel-ops/scripts/check_server_health.py).
4. Inspecione o estado real dos containers (`docker ps`, `docker exec <c> env`, `docker logs --since 5m --timestamps`), código empacotado na imagem ativa e tabelas do Traefik de forma independente.
5. Aplique a correção na fonte (código, Dockerfile, configuração de rede ou Traefik) e teste a resposta pública (`curl -s -i https://...`) antes de responder ao usuário.

---

## 🔑 2. Dados de Acesso ao Servidor

- **Host:** `72.60.255.170`
- **Usuário:** `root`
- **Credenciais:** Configuradas em `.env` (`MINDFLOW / Servidor Produção`)
- **Porta SSH:** `22`
- **Painel Web:** `https://72.60.255.170:3000` (ou domínio interno do Easypanel)

### Matriz de Projects OpenAI por Serviço
| Serviço Easypanel | Project OpenAI | `project_id` | Variável no `.env` Local |
|---|---|---|---|
| `whatsapp_general_github` / `whatsapp_general_worker` | `mindflow-prod-whatsapp` | `proj_09hCPZVC2oQVZE6rpbuhlzqF` | `OPENAI_API_KEY_WHATSAPP_GENERAL` |
| `post-call-processing_api` | `mindflow-prod-postcall` | `proj_xdFsZ8MkUVupN317r86mwnM3` | `OPENAI_API_KEY_POST_CALL` |
| `prompt_ops_prompt-ops-api` / `prompt_ops_prompt-ops-worker` | `mindflow-promptops` | `proj_Cjru8ourjkndiDk4xQv5QRls` | `OPENAI_API_KEY_PROMPT_OPS` |
| Desenvolvimento Local (`Usefull_Skills`) | `mindflow-dev-local` | `proj_om9E3GNuM80s1P76NesOl5ne` | `OPENAI_API_KEY_DEV_LOCAL` |

---

## 🏗️ 3. Arquitetura de Rede do Easypanel

O Easypanel orquestra os serviços utilizando **Docker Swarm**:

1. **Traefik (`easypanel-traefik`):**
   - Roda como serviço na porta `80` e `443`.
   - Lê arquivos dinâmicos em `/etc/easypanel/traefik/config/main.yaml`.
   - Conectado à rede overlay `easypanel`.
2. **Redes Overlay:**
   - `easypanel`: Rede compartilhada entre o Traefik e os serviços para roteamento público.
   - `easypanel-<projeto>`: Rede interna **isolada por projeto** (ex: `easypanel-hub`, `easypanel-call`, `easypanel-post-call-processing`). **Atenção:** Containers em projetos distintos **NÃO** enxergam hostnames internos nem instâncias Redis privados de outro projeto (ex.: `post-call-processing_api` não resolve `http://pre-call-processing:8000` nem `call_redis:6379`; deve usar a URL HTTPS pública/Traefik `https://call-github.bkpxmb.easypanel.host/webhook` e nunca presumir `REDIS_URL` sem checar `docker exec <c> env`).
3. **Resolução de Nomes no Swarm:**
   - `<serviço>` (ex: `hub_github`): Resolve para o **Virtual IP (VIP)** gerenciado por IPVS.
   - `tasks.<serviço>` (ex: `tasks.hub_github`): Resolve **diretamente para os IPs reais dos containers** ativos (DNS round-robin).

---

## ⚡ 4. O Fenômeno Swarm VIP vs `tasks.<serviço>` (502 Bad Gateway)

> [!WARNING]
> **Causa número 1 de "502 Bad Gateway" fantasma no Easypanel:**
> O container da aplicação está vivo, rodando e respondendo 200 na porta interna, mas o Traefik devolve 502 com timeout de 6 segundos.
> 
> **Por que ocorre?** O Traefik foi configurado com a URL do VIP (`http://hub_github:3000/`). A tabela IPVS do kernel do host pode travar ou perder a rota do VIP durante deploys e recriações de containers. O pacote TCP SYN sofre timeout.
>
> **Solução Imediata:** 
> Alterar a URL do serviço no arquivo `/etc/easypanel/traefik/config/main.yaml` para usar o prefixo `tasks.` (ex: `http://tasks.hub_github:3000/` e `http://tasks.hub_hub-backend:8000/`). O Traefik recarrega o arquivo em tempo real sem downtime e o tráfego volta instantaneamente.

---

## 📋 5. Protocolo de Diagnóstico em 4 Passos

Para investigar qualquer falha no servidor:

### Passo 1: Estado dos Serviços
```bash
docker service ls
docker ps
```
- Se o container estiver com `STATUS: Restarting` ou reiniciando a cada poucos segundos, é **Crash no Boot** (veja Passo 2).
- Se estiver `STATUS: Up`, mas o domínio público der 502, é **Roteamento de Rede / Traefik** (veja Passo 3).

### Passo 2: Investigar Logs de Crash da Aplicação
```bash
docker logs --tail 50 $(docker ps -q --filter name=<nome_do_servico>)
```
Erros comuns:
- `OOMKilled: true` ou saída 137: Container estourou a memória RAM.
- `ZoneInfoNotFoundError`: Falta do pacote `tzdata` na imagem base.
- `ERR_ERL_PERMISSIVE_TRUST_PROXY`: `express-rate-limit` sem `validate: { trustProxy: false }`.

### Passo 3: Testar Conexão Direta do Traefik para o Container
Entre no container do Traefik e teste o endpoint de saúde:
```bash
TRAEFIK_CID=$(docker ps -q --filter name=traefik)
# Teste via tasks (direto ao container):
docker exec $TRAEFIK_CID wget -T 3 -qO- http://tasks.<nome_servico>:<porta>/health
# Teste via VIP (se falhar, o VIP está travado):
docker exec $TRAEFIK_CID wget -T 3 -qO- http://<nome_servico>:<porta>/health
```

### Passo 4: Corrigir Traefik se o VIP estiver travado
Se o teste com `tasks.<serviço>` funcionar e o teste com VIP falhar:
```bash
sed -i 's|"url": "http://<nome_servico>:<porta>/"|"url": "http://tasks.<nome_servico>:<porta>/"|g' /etc/easypanel/traefik/config/main.yaml
```

### Passo 5: Protocolo Pós-Push de Verificação de Deploy Automático (API + Worker)
Após qualquer push na `main`:
1. **Acompanhe a rotação do container** comparando o sufixo/ID em `docker ps` e `docker inspect --format 'Created={{.Created}}' <container>`.
2. **Confirme o código dentro do container em todos os serviços do repositório (API e Worker ARQ):**
   ```bash
   docker exec <container_api> grep -n "<trecho_novo>" /app/<arquivo>.py
   docker exec <container_worker> grep -n "<trecho_novo>" /app/<arquivo>.py
   ```
   *(Se o usuário alterar variáveis `.env` no Easypanel quase ao mesmo tempo que um push no GitHub, o Easypanel pode recriar o container imediatamente com a imagem `:latest` **antiga** antes do término do build do commit, ou atualizar a API sem atualizar um serviço Worker separado.)*
3. **Extraia logs sempre com janela temporal e timestamps** nos dois lados da integração:
   ```bash
   docker logs --since 3m --timestamps <container> 2>&1
   ```

---

## 📚 6. Catálogo de Erros e Soluções Conhecidas (Histórico Vivo)

### Caso 1: Full Sync no Startup (OOM Kill / Crash Loop)
- **Sintoma:** Container Uvicorn reinicia continuamente (PID volta sempre para 7 ou 1), log pára logo após startup.
- **Causa:** Pipeline de ETL automática rodando no `lifespan` do FastAPI sem base local, tentando carregar centenas de milhares de linhas para o Pandas.
- **Solução:** Remover ETL do startup. Manter apenas no cron agendado e expor rota manual `POST /api/etl/run`.

### Caso 2: Falta de `tzdata` em Imagens Slim
- **Sintoma:** `zoneinfo.ZoneInfoNotFoundError: 'No time zone found with key America/Sao_Paulo'`.
- **Causa:** Imagens `python:3.xx-slim` e `alpine` não incluem tabelas de timezone IANA.
- **Solução:** Adicionar `tzdata` no `apt-get` e `tzdata>=2024.1` no `requirements.txt`.

### Caso 3: Incompatibilidade de `trust proxy` com `express-rate-limit` v7/v8
- **Sintoma:** `ValidationError: The Express 'trust proxy' setting is true... code: 'ERR_ERL_PERMISSIVE_TRUST_PROXY'`.
- **Causa:** O Express configurado com `app.set('trust proxy', true)` é rejeitado por padrão pelo `express-rate-limit`.
- **Solução:** Usar `app.set('trust proxy', 1)` e adicionar `validate: { trustProxy: false }` nas opções do `rateLimit()`.

### Caso 4: Proxy Interno do Hub Frontend para o Backend
- **Sintoma:** Painel do Hub abre, mas todos os cards e gráficos mostram 502 Bad Gateway.
- **Causa:** O `server.js` tentava chamar o backend através de rota pública externa que não existia ou estava inacessível.
- **Solução:** Implementar fallback automático com `tasks.hub_hub-backend:8000` ou `http://hub_hub-backend:8000` via rede interna do Docker.

### Caso 5: Workers Desligados (0/1 réplicas) por Encerramento Gracioso (`on-failure` vs `any`)
- **Sintoma:** Workers ARQ em segundo plano (`call_predict_worker`, `call_worker-pre-call`, `prompt_ops_prompt-ops-worker`, `schedule_service_worker`) ficam com réplicas `0/1` no Swarm com `DESIRED STATE: Shutdown` e `CURRENT STATE: Complete` (`Exited (0)`).
- **Causa:** O Docker Swarm por padrão define `RestartPolicy.Condition = "on-failure"`. Quando um worker recebe um sinal como SIGTERM (durante deploys, reboots ou reinícios pelo Easypanel), o framework ARQ finaliza graciosamente as tarefas e encerra com código 0. Com a condição `on-failure`, o Swarm assume que o container cumpriu sua execução com sucesso e encerra o serviço sem religá-lo.
- **Solução:** Atualizar a política de restart do serviço para `any`:
  ```bash
  docker service update --restart-condition any --force <nome_do_worker>
  ```
  Dessa forma, o Docker Swarm garante que novos containers do worker sejam sempre instanciados de forma ininterrupta.

### Caso 6: Container Recriado com Imagem `:latest` Antiga Durante Edição Concorrente de `.env` (ou Worker Defasado da API)
- **Sintoma:** `docker ps` mostra container recém-criado (`Created` há poucos segundos), mas a feature recém-pushada na `main` não executa.
- **Causa:** Salvar variáveis `.env` no Easypanel dispara `docker service update` imediato usando a imagem local `:latest` atual, antes de o webhook de build do GitHub terminar de compilar o novo commit; além disso, serviços com múltiplos containers do mesmo repo (ex.: `call_github` e `call_worker-pre-call`) precisam ambos rodar a imagem nova.
- **Solução:** Sempre validar com `docker exec <container> grep -n "<assinatura_do_commit>" /app/<arquivo>.py` tanto na API quanto no Worker antes de iniciar testes E2E.

### Caso 7: Logs `print()` Invisíveis em `docker logs` por Buffering de `stdout` (`PYTHONUNBUFFERED` Vazio)
- **Sintoma:** A rota FastAPI retorna `200 OK`, mas `print("[DEBUG] ...")` inserido no handler assíncrono não aparece em `docker logs`.
- **Causa:** Containers Python sem TTY e sem `PYTHONUNBUFFERED=1` ativo retêm `sys.stdout` em buffer de bloco (4–8 KB).
- **Solução:** Usar `logger.info/warning/error` do Python/Uvicorn ou passar `flush=True` em `print(..., flush=True)`, além de definir `ENV PYTHONUNBUFFERED=1` no `Dockerfile`.

---

## 🔄 7. Regra para Atualização Desta Skill

Sempre que você, como agente, resolver um novo problema de infraestrutura, siga este fluxo:
1. Resolva o problema no servidor.
2. Adicione uma nova entrada na seção **6. Catálogo de Erros e Soluções Conhecidas** deste arquivo com: Sintoma, Causa e Solução.
3. Adicione o resumo no arquivo `docs/memory.md`.
4. Faça commit e push das atualizações para o repositório `Usefull_Skills`.
