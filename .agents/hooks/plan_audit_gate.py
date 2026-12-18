# %%
import json
import os
import sys
from pathlib import Path


def _allow_stop() -> None:
    """Emit empty JSON object allowing the agent loop to stop."""
    sys.stdout.write("{}\n")
    sys.stdout.flush()


def _continue_stop(reason: str) -> None:
    """Block stop and instruct the agent to complete the audit."""
    payload = {
        "decision": "continue",
        "reason": reason,
    }
    sys.stdout.write(json.dumps(payload, ensure_ascii=False) + "\n")
    sys.stdout.flush()


def _load_transcript_lines(transcript_path: str) -> list[dict]:
    """Read JSONL transcript safely; return parsed objects."""
    if not transcript_path or not os.path.exists(transcript_path):
        return []
    entries = []
    with open(transcript_path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                entries.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return entries


def _extract_tool_calls(entry: dict) -> list[dict]:
    """Extract tool_calls from a transcript entry regardless of nesting."""
    calls = entry.get("tool_calls")
    if isinstance(calls, list):
        return calls
    return []


def _parse_args(raw_args) -> dict:
    """Parse tool call args which may be dict or JSON-encoded string."""
    if isinstance(raw_args, dict):
        return raw_args
    if isinstance(raw_args, str):
        try:
            parsed = json.loads(raw_args)
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass
    return {}


def _is_plan_write(tool_name: str, args: dict) -> bool:
    """Check if tool call creates or edits implementation_plan.md."""
    if tool_name not in ("write_file", "edit_file"):
        return False
    path = str(args.get("Path", "")).strip('"').lower()
    return path.endswith("implementation_plan.md")


def _classify_auditor_subagent(args: dict) -> set[str]:
    """Identify which mandatory auditor roles a subagent call fulfills."""
    matched: set[str] = set()
    type_name = str(args.get("TypeName", "")).strip('"').lower()
    role = str(args.get("Role", "")).strip('"').lower()
    prompt = str(args.get("Prompt", "")).lower()

    if type_name == "self" or "reposit" in role or "banco" in role or "reposit" in prompt:
        if "auditor" in role or "audit" in prompt or "reposit" in role:
            matched.add("repo_db_auditor")

    if type_name == "research" or "documenta" in role or "risco" in role or "incongru" in prompt:
        if "auditor" in role or "audit" in prompt or "risco" in role or "documenta" in role:
            matched.add("doc_risk_auditor")

    return matched


def _has_verified_evidence_section(artifact_dir: str) -> bool:
    """Check if implementation_plan.md contains the mandatory evidence section."""
    if not artifact_dir:
        return False
    plan_path = Path(artifact_dir) / "implementation_plan.md"
    if not plan_path.exists():
        return False
    content = plan_path.read_text(encoding="utf-8", errors="replace")
    return "## Evidências Verificadas" in content or "## Evidencias Verificadas" in content


def evaluate_stop_hook(data: dict) -> dict | None:
    """Return None to allow stop, or a dict with decision/reason to block."""
    if data.get("terminationReason") not in (None, "", "NO_TOOL_CALL"):
        return None
    if data.get("continuationActive"):
        return None

    artifact_dir = data.get("artifactDirectoryPath", "")
    transcript_path = data.get("transcriptPath", "")
    plan_file = Path(artifact_dir) / "implementation_plan.md" if artifact_dir else None

    if not plan_file or not plan_file.exists():
        return None

    entries = _load_transcript_lines(transcript_path)
    last_user_idx = -1
    first_plan_write_in_turn = -1

    for idx, entry in enumerate(entries):
        if entry.get("source") == "USER":
            last_user_idx = idx
            first_plan_write_in_turn = -1
            continue
        for tc in _extract_tool_calls(entry):
            tname = tc.get("name", "")
            targs = _parse_args(tc.get("args", {}))
            if _is_plan_write(tname, targs) and first_plan_write_in_turn == -1:
                first_plan_write_in_turn = idx

    # Only enforce if implementation_plan.md was written/edited in the current turn
    if first_plan_write_in_turn <= last_user_idx or first_plan_write_in_turn == -1:
        return None

    auditors_found: set[str] = set()
    for entry in entries[first_plan_write_in_turn + 1:]:
        for tc in _extract_tool_calls(entry):
            if tc.get("name") == "invoke_subagent":
                targs = _parse_args(tc.get("args", {}))
                auditors_found |= _classify_auditor_subagent(targs)

    missing = []
    if "repo_db_auditor" not in auditors_found:
        missing.append("Subagente 1 (self: Auditor de Repositórios e Banco)")
    if "doc_risk_auditor" not in auditors_found:
        missing.append("Subagente 2 (research: Auditor de Documentação e Riscos)")

    has_evidence = _has_verified_evidence_section(artifact_dir)

    if missing or not has_evidence:
        parts = []
        if missing:
            parts.append("subagentes pendentes após a escrita do plano: " + ", ".join(missing))
        if not has_evidence:
            parts.append("seção obrigatória `## Evidências Verificadas e Riscos Auditados` ausente no implementation_plan.md")
        return {
            "decision": "continue",
            "reason": (
                "BLOQUEIO DE GOVERNANÇA (plan-audit-gate): "
                + "; ".join(parts)
                + ". Carregue `.agents/skills/plan-auditor/SKILL.md`, execute os 2 subagentes auditores em paralelo, incorpore os achados no plano e inclua a seção `## Evidências Verificadas e Riscos Auditados` antes de entregar ao usuário."
            ),
        }

    return None


def main() -> None:
    """Entrypoint reading Stop hook payload from stdin."""
    try:
        raw = sys.stdin.read()
        data = json.loads(raw) if raw.strip() else {}
    except Exception:
        _allow_stop()
        return

    result = evaluate_stop_hook(data)
    if result is None:
        _allow_stop()
    else:
        _continue_stop(result["reason"])


if __name__ == "__main__":
    main()
