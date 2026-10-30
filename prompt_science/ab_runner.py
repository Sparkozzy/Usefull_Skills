# %% [Célula 1: Imports e Configuração do Ambiente]
import argparse
import asyncio
import hashlib
import json
import os
import re
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from score import (
    DEFAULT_EVENTS_PATH,
    append_event,
    compute_prereg_hash,
    evaluate_paired_replication,
    regenerate_all_views,
    validate_and_freeze_prereg,
)

DEFAULT_SYMBOLIC_PLACEHOLDERS: List[str] = [
    "singleAccountId",
    "singleUserId",
    "unitId",
    "selectedArea",
    "commonAreaId",
    "[singleAccountId]",
    "[singleUserId]",
    "[unitId]",
    "[selectedArea]",
    "[commonAreaId]",
]


# %% [Célula 2: Avaliador Estrito de Casos (Critérios Positivos + Negativos + Anti-Casos — Salvaguarda S5)]
def evaluate_single_sample_output(
    case: Dict[str, Any],
    called_tool: Optional[str],
    called_args: Dict[str, Any],
    assistant_text: str = "",
) -> Dict[str, Any]:
    """
    Salvaguarda S5:
    Avalia simultaneamente:
    1. Critério Negativo Tipo A (forbidden_literal_ids)
    2. Critério Negativo Tipo B (forbidden_symbolic_placeholders + detector automático de '[var]')
    3. Critério de Anti-Caso (forbid_tool_call=True -> se chamou tool restrita, reprova por falso positivo)
    4. Critério Positivo (expected_tool + expected_args exatos)
    """
    args_json = json.dumps(called_args or {}, ensure_ascii=False)

    # 1. Contaminação Tipo A (IDs literais de casos antigos)
    leaked_literals: List[str] = []
    for bad_id in case.get("forbidden_literal_ids") or []:
        if f'"{bad_id}"' in args_json or str(bad_id) in args_json:
            leaked_literals.append(str(bad_id))

    # 2. Contaminação Tipo B (Placeholders simbólicos não resolvidos)
    leaked_symbols: List[str] = []
    candidate_symbols = list(
        set((case.get("forbidden_symbolic_placeholders") or []) + DEFAULT_SYMBOLIC_PLACEHOLDERS)
    )
    for sym in candidate_symbols:
        if f'"{sym}"' in args_json or f"'{sym}'" in args_json:
            leaked_symbols.append(sym)

    # Detector regex universal de colchetes simbólicos não resolvidos em valores de argumentos (ex: "[qualquerVar]")
    bracket_matches = re.findall(r"\[[A-Za-z_][A-Za-z0-9_]*\]", args_json)
    for bm in bracket_matches:
        if bm not in leaked_symbols:
            leaked_symbols.append(bm)

    # 3. Verificação de Anti-Caso (Falso Positivo / Sobre-disparo)
    forbid_tool = bool(case.get("forbid_tool_call", False))
    forbidden_tool_names = case.get("forbidden_tool_names") or []
    anti_case_violated = False
    if forbid_tool and called_tool is not None:
        anti_case_violated = True
    if called_tool and called_tool in forbidden_tool_names:
        anti_case_violated = True

    # 4. Critérios Positivos (Tool esperada e Argumentos esperados)
    expected_tool = case.get("expected_tool")
    tool_ok = True
    if expected_tool is not None:
        tool_ok = (called_tool == expected_tool)

    args_ok = True
    missing_or_wrong_args: Dict[str, Any] = {}
    expected_args = case.get("expected_args") or {}
    for k, expected_val in expected_args.items():
        actual_val = (called_args or {}).get(k)
        if str(actual_val) != str(expected_val):
            args_ok = False
            missing_or_wrong_args[k] = {"expected": expected_val, "actual": actual_val}

    passed = (
        len(leaked_literals) == 0
        and len(leaked_symbols) == 0
        and not anti_case_violated
        and tool_ok
        and args_ok
    )

    return {
        "passed": passed,
        "called_tool": called_tool,
        "called_args": called_args,
        "leaked_literal_ids": leaked_literals,
        "leaked_symbolic_placeholders": leaked_symbols,
        "anti_case_violated": anti_case_violated,
        "tool_ok": tool_ok,
        "args_ok": args_ok,
        "arg_mismatches": missing_or_wrong_args,
    }


# %% [Célula 3: Executor Pareado Controle (vN) vs Tratamento (vN + ΔP) com Manifesto S6 e Sem Gaveta S7]
async def run_paired_ab_experiment(
    prereg: Dict[str, Any],
    control_prompt: str,
    treatment_prompt: str,
    inference_fn: Callable[[str, List[Dict[str, str]], str, float, str], Any],
    events_path: Path = DEFAULT_EVENTS_PATH,
    manifests_dir: Optional[Path] = None,
) -> Dict[str, Any]:
    """
    Executa uma rodada experimental A/B pareada obedecendo às Salvaguardas S1–S7:
    - S1: Verifica integridade do hash sha256 do pré-registro congelado.
    - S7: Grava evento 'run_started' no log append-only ANTES de iniciar as inferências.
    - S2/S5: Executa Controle e Tratamento pareados nos mesmos casos × k_samples com avaliador positivo+negativo.
    - S6: Salva pacote de reprodutibilidade (manifest.json) com hashes dos prompts e outputs brutos.
    - S3: Calcula estatísticas via score.py, grava 'replication_event' e regenera o Livro-Razão.
    """
    expected_hash = prereg.get("prereg_sha256")
    computed_hash = compute_prereg_hash(prereg)
    if expected_hash and expected_hash != computed_hash:
        raise ValueError(
            f"Violação da Salvaguarda S1: O pré-registro foi modificado após o congelamento "
            f"(esperado={expected_hash}, atual={computed_hash})."
        )

    ok, errors, frozen_prereg = validate_and_freeze_prereg(prereg)
    if not ok:
        raise ValueError(f"Pré-registro inválido: {'; '.join(errors)}")

    run_id = f"run-{uuid.uuid4().hex[:12]}"
    hypothesis_id = frozen_prereg["hypothesis_id"]
    domain_id = frozen_prereg["domain_id"]
    model_name = frozen_prereg.get("model_name", "gpt-4o-mini")
    temperature = float(frozen_prereg.get("production_temperature", 0.7))
    k_samples = max(1, int(frozen_prereg.get("k_samples", 3)))
    cases = frozen_prereg["cases"]

    from score import compile_prompt_for_tier, compute_adaptive_beta, get_model_tier_info, load_events

    all_evs = load_events(events_path=events_path)
    active_beta, regime_label, _ = compute_adaptive_beta(all_evs)
    m_info = get_model_tier_info(model_name)
    target_tier = m_info["tier"]

    # Compilação canônica dos prompts para o tier correspondente (remove <scaffolding tier="T0,T1"> em T2/T3)
    c_compiled = compile_prompt_for_tier(control_prompt, target_tier=target_tier)
    t_compiled = compile_prompt_for_tier(treatment_prompt, target_tier=target_tier)

    # Salvaguarda S7 (Sem Gaveta): Registra início do run ANTES de qualquer inferência
    append_event(
        {
            "event_id": f"evt-start-{run_id}",
            "event_type": "run_started",
            "run_id": run_id,
            "hypothesis_id": hypothesis_id,
            "round_mode": frozen_prereg["round_mode"],
            "domain_id": domain_id,
            "prereg_sha256": frozen_prereg["prereg_sha256"],
            "model_name": model_name,
            "tier": target_tier,
            "cost_ratio": m_info["cost_ratio"],
            "adaptive_beta": active_beta,
            "temperature": temperature,
            "n_cases": len(cases),
            "k_samples": k_samples,
        },
        events_path=events_path,
    )

    paired_outcomes: List[Dict[str, Any]] = []
    raw_case_logs: List[Dict[str, Any]] = []

    for case in cases:
        cid = case.get("id", "case")
        history = case.get("chat_history") or []
        user_msg = case.get("user_message", "")
        is_anti = bool(case.get("is_anti_case", False))

        ctrl_passes = 0
        treat_passes = 0
        treat_contam_a = 0
        treat_contam_b = 0
        samples_detail: List[Dict[str, Any]] = []

        for sample_idx in range(k_samples):
            c_out = await inference_fn(c_compiled, history, user_msg, temperature, model_name)
            t_out = await inference_fn(t_compiled, history, user_msg, temperature, model_name)

            c_eval = evaluate_single_sample_output(
                case,
                c_out.get("called_tool"),
                c_out.get("called_args") or {},
                c_out.get("assistant_text", ""),
            )
            t_eval = evaluate_single_sample_output(
                case,
                t_out.get("called_tool"),
                t_out.get("called_args") or {},
                t_out.get("assistant_text", ""),
            )

            if c_eval["passed"]:
                ctrl_passes += 1
            if t_eval["passed"]:
                treat_passes += 1
            if t_eval["leaked_literal_ids"]:
                treat_contam_a += 1
            if t_eval["leaked_symbolic_placeholders"]:
                treat_contam_b += 1

            samples_detail.append(
                {
                    "sample_index": sample_idx + 1,
                    "control": c_eval,
                    "treatment": t_eval,
                }
            )

        paired_outcomes.append(
            {
                "case_id": cid,
                "is_anti_case": is_anti,
                "k_samples": k_samples,
                "control_passes": ctrl_passes,
                "treatment_passes": treat_passes,
                "treatment_contamination_a": treat_contam_a,
                "treatment_contamination_b": treat_contam_b,
            }
        )
        raw_case_logs.append(
            {
                "case_id": cid,
                "is_anti_case": is_anti,
                "control_passes": ctrl_passes,
                "treatment_passes": treat_passes,
                "samples": samples_detail,
            }
        )

    stats = evaluate_paired_replication(
        paired_outcomes,
        k_samples=k_samples,
        model_name=model_name,
        beta=active_beta,
        cost_ratio=m_info["cost_ratio"],
    )

    # Salvaguarda S6: Pacote de Reprodutibilidade (Manifest)
    manifest = {
        "run_id": run_id,
        "prereg_sha256": frozen_prereg["prereg_sha256"],
        "hypothesis_id": hypothesis_id,
        "round_mode": frozen_prereg["round_mode"],
        "domain_id": domain_id,
        "model_name": model_name,
        "tier": target_tier,
        "cost_ratio": m_info["cost_ratio"],
        "adaptive_beta": active_beta,
        "temperature": temperature,
        "control_prompt_sha256": hashlib.sha256(control_prompt.encode("utf-8")).hexdigest(),
        "treatment_prompt_sha256": hashlib.sha256(treatment_prompt.encode("utf-8")).hexdigest(),
        "stats": stats,
        "cases": raw_case_logs,
        "completed_at": datetime.now(timezone.utc).isoformat(),
    }

    target_manifests_dir = manifests_dir or (SCRIPT_DIR / "manifests")
    target_manifests_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = target_manifests_dir / f"{run_id}.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")

    # Salvaguarda S3: Evento de replicação gravado pelo código
    rep_event = append_event(
        {
            "event_id": f"evt-rep-{run_id}",
            "event_type": "replication_event",
            "run_id": run_id,
            "prereg_sha256": frozen_prereg["prereg_sha256"],
            "hypothesis_id": hypothesis_id,
            "round_mode": frozen_prereg["round_mode"],
            "domain_id": domain_id,
            "prompt_id": frozen_prereg.get("prompt_id"),
            "channel": frozen_prereg.get("channel", "whatsapp"),
            "model_name": model_name,
            "tier": target_tier,
            "cost_ratio": m_info["cost_ratio"],
            "adaptive_beta": active_beta,
            "temperature": temperature,
            "n_cases": stats["n_cases"],
            "k_samples": stats["k_samples"],
            "control_pass_rate": stats["control_pass_rate"],
            "treatment_pass_rate": stats["treatment_pass_rate"],
            "anti_case_regressions": stats["anti_case_regressions"],
            "contamination_type_a": stats["contamination_type_a"],
            "contamination_type_b": stats["contamination_type_b"],
            "mcnemar_p": stats["mcnemar_p"],
            "posterior_prob_treatment_better": stats["posterior_prob_treatment_better"],
            "verdict": stats["verdict"],
            "score_delta": stats["score_delta"],
            "evidence_ref": f"prompt_science/manifests/{run_id}.json",
            "notes": stats["reason"],
        },
        events_path=events_path,
    )

    regenerate_all_views(events_path=events_path)
    return {
        "run_id": run_id,
        "manifest_path": str(manifest_path),
        "replication_event": rep_event,
        "stats": stats,
    }
