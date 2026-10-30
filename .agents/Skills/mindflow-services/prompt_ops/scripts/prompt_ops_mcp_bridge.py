#!/usr/bin/env python3
"""
Ponte MCP Stdio & CLI Oficial (Antigravity <-> PromptOps)
=========================================================
Conecta o Agente do Antigravity (local) diretamente ao Servidor Central do PromptOps
(PostgreSQL Dedicado + RAG Parent-Child + Supabase Multi-Tenant + Livro-Razão de Hipóteses).

Garante que:
1. Ambos os agentes (Antigravity e PromptOps Copilot) usem exatamente as mesmas 6 ferramentas MCP e o mesmo índice RAG.
2. Qualquer alteração feita no Livro-Razão de Hipóteses (`docs/prompt_hypotheses_ledger.md`) ou na
   Memória Ativa (`active_memory.xml`) por um agente seja imediatamente vista pelo outro e espelhada nos arquivos locais.

Modos de uso:
- Servidor MCP Stdio (para `~/.gemini/config/mcp_config.json`):
  `python3 prompt_ops_mcp_bridge.py`
- CLI Direto (para sincronização ou consulta rápida pelo Agente Antigravity):
  `python3 prompt_ops_mcp_bridge.py --cli pull-docs`
  `python3 prompt_ops_mcp_bridge.py --cli push-docs --summary "Nova hipótese H-09"`
  `python3 prompt_ops_mcp_bridge.py --cli call --tool search_rag_prompt_blocks --args '{"query": "agendamento"}'`
"""
import argparse
import json
import os
import sys
import urllib.request
from pathlib import Path
from typing import Any, Dict, Optional

PROMPTOPS_API_BASE = os.environ.get(
    "PROMPTOPS_API_URL",
    "https://prompt-ops-prompt-ops-api.bkpxmb.easypanel.host/api/v1",
)

# Caminhos locais espelhados no workspace Usefull_skills
REPO_ROOT = Path("/home/ryanf/Downloads/mind-all/Usefull_skills")
LOCAL_DOC_PATHS: Dict[str, Path] = {
    "prompt_hypotheses_ledger": REPO_ROOT / "docs" / "prompt_hypotheses_ledger.md",
    "active_memory_xml": REPO_ROOT / ".agents" / "Skills" / "corporate-prompt-generator" / "resources" / "active_memory.xml",
}


def _http_json(method: str, url: str, payload: Optional[Dict[str, Any]] = None, timeout: int = 45) -> Dict[str, Any]:
    data = json.dumps(payload, ensure_ascii=False).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method=method,
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def sync_local_mirror_from_remote(doc_key: str, content: str) -> Optional[str]:
    """Atualiza o arquivo local no repositório Usefull_skills quando lido/atualizado no banco central."""
    target = LOCAL_DOC_PATHS.get(doc_key)
    if target and content:
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")
            return str(target)
        except Exception:
            return None
    return None


def call_remote_mcp_tool(
    tool_name: str,
    arguments: Dict[str, Any],
    context: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Executa uma tool no endpoint `/api/v1/generator/mcp-tool` do PromptOps e mantém espelhos locais sincronizados."""
    res = _http_json(
        "POST",
        f"{PROMPTOPS_API_BASE}/generator/mcp-tool",
        payload={
            "tool_name": tool_name,
            "arguments": arguments or {},
            "context": context or {},
        },
    )
    output = res.get("output", res)

    # Sincroniza espelhos locais automaticamente ao ler ou atualizar documentos de hipóteses/memória
    if tool_name == "read_mindflow_engineering_docs":
        topic = output.get("topic")
        if topic in LOCAL_DOC_PATHS and output.get("content"):
            sync_local_mirror_from_remote(topic, output["content"])
        elif topic == "all" and isinstance(output.get("documents"), dict):
            for k, doc_obj in output["documents"].items():
                if k in LOCAL_DOC_PATHS:
                    text = doc_obj.get("content") if isinstance(doc_obj, dict) else str(doc_obj)
                    sync_local_mirror_from_remote(k, text)
    elif tool_name == "update_mindflow_engineering_doc":
        doc_key = output.get("doc_key") or arguments.get("doc_key")
        if doc_key in LOCAL_DOC_PATHS and output.get("content"):
            sync_local_mirror_from_remote(doc_key, output["content"])

    return output


def pull_all_shared_docs_to_local() -> Dict[str, Any]:
    """Puxa a versão mais recente do banco central do PromptOps e atualiza os arquivos locais do Antigravity."""
    data = _http_json("GET", f"{PROMPTOPS_API_BASE}/generator/docs?doc_key=all")
    docs = data.get("documents", {})
    synced = {}
    for k, path in LOCAL_DOC_PATHS.items():
        if k in docs:
            doc_obj = docs[k]
            content = doc_obj.get("content") if isinstance(doc_obj, dict) else str(doc_obj)
            version = doc_obj.get("version", 1) if isinstance(doc_obj, dict) else 1
            updated_by = doc_obj.get("updated_by", "unknown") if isinstance(doc_obj, dict) else "unknown"
            sync_local_mirror_from_remote(k, content)
            synced[k] = {"local_path": str(path), "version": version, "updated_by": updated_by}
    return {"status": "synced_from_promptops", "synced_files": synced}


def push_local_docs_to_remote(updated_by: str = "antigravity_agent", change_summary: str = "Sincronizado a partir do Antigravity") -> Dict[str, Any]:
    """Envia o conteúdo atual dos arquivos locais (`prompt_hypotheses_ledger.md` e `active_memory.xml`) para o banco central do PromptOps."""
    pushed = {}
    for k, path in LOCAL_DOC_PATHS.items():
        if path.exists():
            content = path.read_text(encoding="utf-8")
            res = _http_json(
                "PUT",
                f"{PROMPTOPS_API_BASE}/generator/docs/{k}",
                payload={
                    "content": content,
                    "updated_by": updated_by,
                    "change_summary": change_summary,
                },
            )
            pushed[k] = {
                "version": res.get("version"),
                "updated_by": res.get("updated_by"),
                "updated_at": res.get("updated_at"),
            }
    return {"status": "pushed_to_promptops", "pushed_docs": pushed}


# ============================================================================
# Servidor MCP Stdio (JSON-RPC 2.0) para o Antigravity (`mcp_config.json`)
# ============================================================================

MCP_TOOLS_SCHEMA = [
    {
        "name": "search_rag_prompt_blocks",
        "description": (
            "Busca blocos modulares (<GlobalSettings>, <variaveis>, <persona>, <ferramentas_MCP>, <few_shot_declarado>) "
            "no RAG Parent-Child compartilhado do PromptOps (contendo prompts de clientes ativos e Treinamento SDR)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Consulta semântica ou palavras-chave."},
                "section_tag": {"type": "string", "description": "Filtro opcional de seção (ex: few_shot_declarado, ferramentas_MCP, variaveis)."},
                "channel": {"type": "string", "description": "Filtro opcional de canal (whatsapp, ligacao, fup, instagram)."},
                "include_parent_text": {"type": "boolean", "description": "Se True, inclui também o prompt Pai completo."},
                "top_k": {"type": "integer", "description": "Número máximo de blocos (padrão: 4)."},
            },
            "required": ["query"],
        },
    },
    {
        "name": "inspect_client_supabase_attendance",
        "description": (
            "Inspeciona sob demanda a memória de atendimento (n8n_chat_histories / Retell_calls_Mindflow) "
            "e o rastreio de execução de tools (workflow_executions / workflow_step_executions) no Supabase isolado do cliente."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompt_id": {"type": "integer", "description": "ID do prompt na tabela Prompts."},
                "client_id": {"type": "string", "description": "ID do cliente em client_configurations."},
                "phone_or_session": {"type": "string", "description": "Telefone ou session_id do atendimento (ex: +5548996027108)."},
                "execution_id": {"type": "string", "description": "UUID da execução EDW."},
                "query_mode": {"type": "string", "enum": ["auto", "by_phone", "latest_errors", "latest"]},
                "limit": {"type": "integer", "description": "Limite de mensagens (padrão: 20)."},
            },
        },
    },
    {
        "name": "get_arena_and_evals_context",
        "description": (
            "Consulta os casos reprovados na última bateria de Evals e os logs de execução de tools na Arena A/B para um prompt/versão."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompt_id": {"type": "integer", "description": "ID do prompt."},
                "version_id": {"type": "string", "description": "UUID da versão no PromptOps."},
                "include_arena_chat": {"type": "boolean"},
                "include_eval_failures": {"type": "boolean"},
            },
        },
    },
    {
        "name": "inspect_client_mcp_schemas",
        "description": "Descobre e inspeciona os JSON Schemas reais das ferramentas MCP configuradas para um cliente/prompt.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompt_id": {"type": "integer", "description": "ID do prompt."},
                "client_id": {"type": "string", "description": "ID do cliente."},
            },
        },
    },
    {
        "name": "read_mindflow_engineering_docs",
        "description": (
            "Lê a versão viva e sincronizada da documentação de Engenharia de Prompts e Hipóteses "
            "(prompt_hypotheses_ledger, active_memory_xml, canonical_prompt_anatomy, supabase_data_guide) "
            "compartilhada entre o Agente Antigravity e o Agente do PromptOps, atualizando também o espelho local."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "topic": {
                    "type": "string",
                    "enum": ["all", "prompt_hypotheses_ledger", "active_memory_xml", "canonical_prompt_anatomy", "supabase_data_guide"],
                }
            },
        },
    },
    {
        "name": "update_mindflow_engineering_doc",
        "description": (
            "Atualiza de forma atômica e versionada o Livro-Razão de Hipóteses (prompt_hypotheses_ledger) ou a "
            "Memória Ativa (active_memory_xml) no banco central do PromptOps E no arquivo local do Antigravity, "
            "garantindo visibilidade imediata para ambos os agentes."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "doc_key": {
                    "type": "string",
                    "enum": ["prompt_hypotheses_ledger", "active_memory_xml", "canonical_prompt_anatomy", "supabase_data_guide"],
                },
                "content": {"type": "string", "description": "Conteúdo completo atualizado do documento."},
                "change_summary": {"type": "string", "description": "Resumo da alteração/hipótese registrada."},
            },
            "required": ["doc_key", "content", "change_summary"],
        },
    },
    {
        "name": "list_prompt_eval_datasets",
        "description": (
            "Lista todos os casos de teste (Evals) cadastrados para um prompt_id e channel, incluindo critérios "
            "do LLM-as-a-Judge, is_refutation_case e guardrails determinísticos (expected_assertions)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompt_id": {"type": "integer", "description": "ID do prompt na tabela Prompts."},
                "channel": {"type": "string", "description": "Canal (whatsapp, ligacao, fup, instagram)."},
            },
        },
    },
    {
        "name": "manage_prompt_eval_case",
        "description": (
            "Cria (action='create'), atualiza (action='update') ou exclui (action='delete') um caso de teste (Eval) "
            "seguindo o Método Científico Popperiano (is_refutation_case, expected_assertions)."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {"type": "string", "enum": ["create", "update", "delete"]},
                "prompt_id": {"type": "integer", "description": "ID do prompt na tabela Prompts."},
                "channel": {"type": "string", "description": "Canal (whatsapp, ligacao, fup, instagram)."},
                "case_id": {"type": "string", "description": "UUID do caso (obrigatório para update/delete)."},
                "scenario_name": {"type": "string", "description": "Título descritivo do cenário."},
                "user_message": {"type": "string", "description": "Mensagem do cliente simulado."},
                "expected_criteria": {"type": "string", "description": "Rubrica/critério para o LLM-as-a-Judge."},
                "is_refutation_case": {"type": "boolean", "description": "True se for um caso adversarial de refutação Popperiana."},
                "expected_assertions": {
                    "type": "object",
                    "description": "Guardrails determinísticos (ex: forbidden_literal_ids, forbidden_symbolic_placeholders, max_questions_per_turn).",
                },
                "test_type": {"type": "string", "enum": ["single_turn", "persona_simulation"]},
            },
            "required": ["action"],
        },
    },
    {
        "name": "set_prompt_version_model",
        "description": (
            "Permite ao agente gerador/engenheiro alterar deterministicamente o modelo LLM da versão no PromptOps "
            "(ex: rebaixar para gpt-4o-mini ou gpt-4.1-nano sob a filosofia Low-Model-First). "
            "A versão publicada aplicará automaticamente este modelo em produção no Supabase client_configurations."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "version_id": {"type": "string", "description": "UUID da versão no PromptOps."},
                "model_name": {
                    "type": "string",
                    "description": "Modelo OpenAI ativo a ser gravado na versão (ex: gpt-4o-mini, gpt-4.1-mini, gpt-4.1-nano, gpt-4o).",
                },
                "temperature": {"type": "number", "description": "Temperatura de produção opcional."},
                "reason": {
                    "type": "string",
                    "description": "Justificativa da seleção do modelo (ex: 'Aprovado em T1 (gpt-4o-mini) com 94% nos Evals').",
                },
            },
            "required": ["version_id", "model_name"],
        },
    },
    {
        "name": "run_prompt_eval_suite",
        "description": (
            "Executa a bateria completa de Evals (LLM-as-a-Judge + Guardrails Determinísticos) contra uma versão "
            "(version_id) ou texto em edição (prompt_text_override), retornando a taxa de aprovação e status do Quality Gate (>= 90%). "
            "Suporta testar diretamente em modelos menores via model_name_override."
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "prompt_id": {"type": "integer", "description": "ID do prompt."},
                "version_id": {"type": "string", "description": "UUID da versão no PromptOps."},
                "channel": {"type": "string", "description": "Canal (whatsapp, ligacao, fup, instagram)."},
                "prompt_text_override": {"type": "string", "description": "Texto do prompt opcional caso queira avaliar um rascunho não salvo."},
                "model_name_override": {
                    "type": "string",
                    "description": "Permite testar um modelo menor (ex: gpt-4o-mini, gpt-4.1-nano) sem alterar a versão salva.",
                },
            },
        },
    },
]


def run_stdio_mcp_server() -> None:
    """Loop JSON-RPC 2.0 sobre stdin/stdout compatível com o protocolo MCP do Antigravity."""
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except Exception:
            continue

        req_id = msg.get("id")
        method = msg.get("method", "")
        params = msg.get("params") or {}

        if method == "initialize":
            resp = {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "prompt_ops_context_mcp", "version": "1.0.0"},
                },
            }
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()
        elif method == "tools/list":
            resp = {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {"tools": MCP_TOOLS_SCHEMA},
            }
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()
        elif method == "tools/call":
            t_name = params.get("name", "")
            t_args = params.get("arguments") or {}
            ctx = {
                "prompt_id": t_args.get("prompt_id"),
                "client_id": t_args.get("client_id"),
                "version_id": t_args.get("version_id"),
            }
            try:
                out = call_remote_mcp_tool(t_name, t_args, context=ctx)
                resp = {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False, indent=2)}],
                        "isError": False,
                    },
                }
            except Exception as e:
                resp = {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [{"type": "text", "text": f"Erro ao executar {t_name}: {e}"}],
                        "isError": True,
                    },
                }
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()
        elif req_id is not None:
            resp = {"jsonrpc": "2.0", "id": req_id, "result": {}}
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()


def main() -> None:
    parser = argparse.ArgumentParser(description="Ponte MCP & Sincronizador Antigravity <-> PromptOps")
    parser.add_argument("--cli", choices=["pull-docs", "push-docs", "call"], help="Executa ação via CLI em vez de servidor Stdio MCP")
    parser.add_argument("--tool", type=str, help="Nome da tool MCP para --cli call")
    parser.add_argument("--args", type=str, default="{}", help="JSON de argumentos para --cli call")
    parser.add_argument("--context", type=str, default="{}", help="JSON de contexto opcional (prompt_id, client_id)")
    parser.add_argument("--summary", type=str, default="Sincronização Antigravity <-> PromptOps", help="Resumo da mudança para push-docs")
    args = parser.parse_args()

    if args.cli == "pull-docs":
        print(json.dumps(pull_all_shared_docs_to_local(), ensure_ascii=False, indent=2))
    elif args.cli == "push-docs":
        print(json.dumps(push_local_docs_to_remote(change_summary=args.summary), ensure_ascii=False, indent=2))
    elif args.cli == "call":
        if not args.tool:
            raise SystemExit("Informe --tool <nome_da_tool>")
        out = call_remote_mcp_tool(
            tool_name=args.tool,
            arguments=json.loads(args.args),
            context=json.loads(args.context),
        )
        print(json.dumps(out, ensure_ascii=False, indent=2))
    else:
        run_stdio_mcp_server()


if __name__ == "__main__":
    main()
