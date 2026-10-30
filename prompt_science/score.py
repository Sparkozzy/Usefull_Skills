# %% [Célula 1: Imports e Configuração do Ambiente]
import argparse
import hashlib
import json
import math
import os
import re
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

SCRIPT_DIR = Path(__file__).resolve().parent
REPO_ROOT = SCRIPT_DIR.parent
DEFAULT_EVENTS_PATH = SCRIPT_DIR / "events.jsonl"
DEFAULT_LEDGER_PATH = REPO_ROOT / "docs" / "prompt_hypotheses_ledger.md"
DEFAULT_ACTIVE_MEMORY_PATH = (
    REPO_ROOT / ".agents" / "Skills" / "corporate-prompt-generator" / "resources" / "active_memory.xml"
)
DEFAULT_MODEL_TIERS_PATH = SCRIPT_DIR / "model_tiers.json"


def load_model_tiers_config(path: Path = DEFAULT_MODEL_TIERS_PATH) -> Dict[str, Any]:
    """Carrega o catálogo oficial de tiers e modelos OpenAI ativos."""
    if not path.exists():
        return {
            "provider": "openai",
            "adaptive_beta_config": {
                "beta_initial": 0.25,
                "window_runs": 10,
                "thresholds": [
                    {"max_lei": 0.10, "beta": 0.25, "regime_label": "Brando (Padrão)"},
                    {"max_lei": 0.30, "beta": 0.50, "regime_label": "Moderado (Alerta de Escalada)"},
                    {"max_lei": 0.50, "beta": 0.75, "regime_label": "Rigoroso (Contenção de Custo)"},
                    {"max_lei": 1.00, "beta": 1.00, "regime_label": "Severo Máximo (Anti-Preguiça Ativo)"},
                ],
            },
            "tiers": {
                "T0": {"cost_ratio": 1.0, "is_low_tier": True},
                "T1": {"cost_ratio": 4.0, "is_low_tier": True},
                "T2": {"cost_ratio": 16.0, "is_low_tier": False},
                "T3": {"cost_ratio": 64.0, "is_low_tier": False},
            },
            "models": {
                "gpt-4o-mini": {"tier": "T1", "cost_ratio": 4.0},
                "gpt-4o": {"tier": "T2", "cost_ratio": 16.0},
            },
        }
    return json.loads(path.read_text(encoding="utf-8"))


def get_model_tier_info(model_name: Optional[str], tiers_config: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """Retorna tier, cost_ratio e is_low_tier de um modelo."""
    cfg = tiers_config or load_model_tiers_config()
    models = cfg.get("models", {})
    tiers = cfg.get("tiers", {})
    m = models.get(str(model_name).strip().lower()) if model_name else None
    if m:
        tier_id = m.get("tier", "T1")
        cost_ratio = float(m.get("cost_ratio", 4.0))
        is_low = bool(tiers.get(tier_id, {}).get("is_low_tier", True))
        return {"tier": tier_id, "cost_ratio": cost_ratio, "is_low_tier": is_low, "model_name": model_name}
    
    # Inferência heurística para modelos OpenAI não catalogados
    name = str(model_name or "").lower()
    if "nano" in name:
        return {"tier": "T0", "cost_ratio": 1.0, "is_low_tier": True, "model_name": model_name}
    elif "mini" in name or "4o-mini" in name or "flash" in name:
        return {"tier": "T1", "cost_ratio": 4.0, "is_low_tier": True, "model_name": model_name}
    elif "o3" in name or "o4" in name or "gpt-5" in name:
        return {"tier": "T3", "cost_ratio": 32.0, "is_low_tier": False, "model_name": model_name}
    elif "gpt-4" in name:
        return {"tier": "T2", "cost_ratio": 16.0, "is_low_tier": False, "model_name": model_name}
    return {"tier": "T1", "cost_ratio": 4.0, "is_low_tier": True, "model_name": model_name}


def compute_adaptive_beta(events: List[Dict[str, Any]], tiers_config: Optional[Dict[str, Any]] = None) -> Tuple[float, str, float]:
    """
    Calcula dinamicamente beta a partir do Lazy Escalation Index (LEI) nas últimas W rodadas.
    Retorna (beta, regime_label, lei_ratio).
    """
    cfg = tiers_config or load_model_tiers_config()
    b_cfg = cfg.get("adaptive_beta_config", {})
    w_size = int(b_cfg.get("window_runs", 10))
    thresholds = b_cfg.get("thresholds", [])

    replications = [ev for ev in events if ev.get("event_type") == "replication_event"]
    window = replications[-w_size:] if replications else []
    if not window:
        return float(b_cfg.get("beta_initial", 0.25)), "Brando (Padrão)", 0.0

    lazy_count = 0
    for rep in window:
        m_info = get_model_tier_info(rep.get("model_name"), cfg)
        tier = m_info["tier"]
        # Se rodou em T2 ou T3 sem lower_tier_run_ids vinculados, conta como escalada preguiçosa
        if tier in ("T2", "T3") and not rep.get("lower_tier_run_ids"):
            lazy_count += 1

    lei = round(lazy_count / len(window), 2)
    chosen_beta = float(b_cfg.get("beta_initial", 0.25))
    chosen_label = "Brando (Padrão)"

    for th in thresholds:
        if lei <= float(th.get("max_lei", 1.0)):
            chosen_beta = float(th.get("beta", chosen_beta))
            chosen_label = str(th.get("regime_label", chosen_label))
            break

    return chosen_beta, chosen_label, lei


def severity_pass(cost_ratio: float, beta: float = 0.25) -> float:
    """Aprovação com desconto popperiano por tier: pass(r) = 1 / (1 + beta * log2(r))."""
    r = max(1.0, float(cost_ratio))
    val = 1.0 / (1.0 + beta * math.log2(r))
    return round(val, 2)


def severity_fail(cost_ratio: float, beta: float = 0.25) -> float:
    """Falha com penalidade popperiana amplificada por tier: fail(r) = -(2 + beta * log2(r))."""
    r = max(1.0, float(cost_ratio))
    val = -(2.0 + beta * math.log2(r))
    return round(val, 2)


def compile_prompt_for_tier(prompt_text: str, target_tier: str) -> str:
    """
    Compila o prompt corporativo conforme o tier do modelo alvo:
    - Se target_tier for T0 ou T1 (modelo pequeno): preserva os blocos <scaffolding tier="T0,T1">,
      removendo apenas as tags delimitadoras para economizar tokens de envelope.
    - Se target_tier for T2 ou T3 (modelo grande): remove os blocos <scaffolding tier="T0,T1"> inteiramente,
      enxugando tokens redundantes e prevenindo context bloat.
    """
    tier = str(target_tier).upper().strip()
    is_low_tier = tier in ("T0", "T1")

    pattern = re.compile(
        r'<scaffolding\b[^>]*\btier=["\']([^"\']+)["\'][^>]*>(.*?)</scaffolding>',
        flags=re.DOTALL | re.IGNORECASE,
    )

    def _replace_scaffolding(match: re.Match) -> str:
        declared_tiers = [t.strip().upper() for t in match.group(1).split(",")]
        inner_content = match.group(2)
        if any(t in declared_tiers for t in (tier, "LOW_ONLY" if is_low_tier else "HIGH_ONLY")):
            return inner_content.strip()
        return ""

    cleaned = pattern.sub(_replace_scaffolding, prompt_text)
    # Limpa linhas vazias excessivas remanescentes
    cleaned = re.sub(r"\n{3,}", "\n\n", cleaned)
    return cleaned.strip()

# Termos específicos proibidos em enunciados de Hipóteses Gerais (Salvaguarda S9 — Teste do Cliente Apagado)
FORBIDDEN_CLIENT_SPECIFIC_TERMS: List[str] = [
    r"\bkravi\b",
    r"\bhs\s*naturais\b",
    r"\bmy\s*gain\b",
    r"\bsituator\b",
    r"\boslo\b",
    r"\brenato\s*paranhos\b",
    r"\bgetUserByPhone\b",
    r"\bgetUserByCPF\b",
    r"\bgetUserByEmail\b",
    r"\bgetSchedulingAreaOptions\b",
    r"\bgetSchedulingAreaId\b",
    r"\bcreateScheduling\b",
    r"\bloadSituatorAccounts\b",
    r"\bsend_whatsapp_message\b",
    r"\bmake_phone_call\b",
    r"\b3398-8088\b",
    r"\b275983\b",
]

# Termos triunfalistas proibidos sem métrica estatística adjacente (Salvaguarda S9 — Disciplina de Linguagem)
FORBIDDEN_TRIUMPHALIST_PHRASES: List[str] = [
    r"\b100%\s+garantid[oa]\b",
    r"\bcomprovad[oa]\s+definitivamente\b",
    r"\binfal[ií]vel\b",
    r"\bdefinitivamente\s+consolidad[oa]\b",
]


# %% [Célula 2: Salvaguardas S1, S5 e S9 — Lint de Generalidade, Linguagem e Pré-Registro Congelado]
def lint_hypothesis_generality(
    hypothesis_id: str,
    title: str,
    general_statement: str,
    scope_conditions: str = "",
) -> Tuple[bool, List[str]]:
    """
    Salvaguarda S9 (Teste do Cliente Apagado):
    Verifica se uma hipótese geral (G-*) não contém nomes de clientes, APIs proprietárias,
    nomes de tools específicas de um tenant ou IDs/telefones literais.
    """
    violations: List[str] = []
    if not hypothesis_id.startswith("G-"):
        violations.append(
            f"ID '{hypothesis_id}' inválido para hipótese geral: deve iniciar com 'G-' (ex: G-PRIOR, G-PRECOND)."
        )

    combined_text = f"{title} || {general_statement} || {scope_conditions}"
    for pattern in FORBIDDEN_CLIENT_SPECIFIC_TERMS:
        m = re.search(pattern, combined_text, flags=re.IGNORECASE)
        if m:
            violations.append(
                f"Termo específico proibido no enunciado geral ('{m.group(0)}'). "
                "Mova nomes de clientes/tools/APIs para Instâncias de Nível 1 ou Especificação de Nível 0."
            )

    return (len(violations) == 0), violations


def lint_scientific_language(report_text: str) -> Tuple[bool, List[str]]:
    """
    Salvaguarda S9 (Disciplina de Linguagem):
    Impede narrativa de vendedor ('comprovado definitivamente', '100% garantido', 'infalível').
    """
    violations: List[str] = []
    for pattern in FORBIDDEN_TRIUMPHALIST_PHRASES:
        m = re.search(pattern, report_text, flags=re.IGNORECASE)
        if m:
            violations.append(
                f"Expressão triunfalista proibida detectada: '{m.group(0)}'. "
                "Relate apenas tamanho amostral (n×k), efeito (Δ), p-valor/posterior e ameaças à validade."
            )
    return (len(violations) == 0), violations


def compute_prereg_hash(prereg_payload: Dict[str, Any]) -> str:
    """
    Salvaguarda S1 (Pré-Registro Congelado):
    Calcula o hash SHA-256 canônico do pré-registro (ignorando campos de hash/assinatura posteriores).
    """
    canonical_copy = {
        k: v
        for k, v in prereg_payload.items()
        if k not in ("prereg_sha256", "frozen_at", "run_id", "status")
    }
    serialized = json.dumps(canonical_copy, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(serialized.encode("utf-8")).hexdigest()


def validate_and_freeze_prereg(prereg: Dict[str, Any]) -> Tuple[bool, List[str], Dict[str, Any]]:
    """
    Valida todas as invariantes metodológicas antes de permitir que uma rodada experimental execute:
    - 1 Rodada = 1 ΔP = 1 Hipótese/Teoria (CREATE ou APPLY).
    - Presença de braço Controle e braço Tratamento.
    - Critérios positivos e negativos em todos os casos de refutação (S5).
    - Pelo menos 20% de Anti-Casos (is_anti_case=True) na bateria (S5).
    """
    errors: List[str] = []

    round_mode = str(prereg.get("round_mode", "")).upper()
    if round_mode not in ("CREATE", "APPLY"):
        errors.append("round_mode deve ser 'CREATE' ou 'APPLY'.")

    hypothesis_id = str(prereg.get("hypothesis_id", "")).strip()
    if not hypothesis_id or "," in hypothesis_id or ";" in hypothesis_id or " " in hypothesis_id:
        errors.append("Regra 1 Rodada = 1 Hipótese violada: informe exatamente um hypothesis_id (ex: 'G-PRIOR').")

    if not prereg.get("failure_mode_id"):
        errors.append("failure_mode_id é obrigatório (ex: 'FM-01' a 'FM-07').")

    if not prereg.get("domain_id"):
        errors.append("domain_id (agente/domínio alvo da replicação) é obrigatório.")

    if not prereg.get("delta_p_description"):
        errors.append("delta_p_description (descrição isolada da única mutação ΔP da rodada) é obrigatória.")

    cases = prereg.get("cases") or []
    if len(cases) < 3:
        errors.append(f"A bateria pré-registrada deve conter no mínimo 3 casos (atual: {len(cases)}).")

    anti_cases = [c for c in cases if c.get("is_anti_case") is True]
    min_anti = max(1, math.ceil(0.20 * len(cases))) if cases else 1
    if len(anti_cases) < min_anti:
        errors.append(
            f"Salvaguarda S5 violada: exigido >= 20% de anti-casos (mínimo {min_anti} de {len(cases)}), "
            f"mas foram encontrados {len(anti_cases)}."
        )

    for idx, c in enumerate(cases):
        cid = c.get("id") or f"case_{idx+1}"
        has_positive = bool(
            c.get("expected_tool")
            or c.get("expected_args")
            or c.get("expected_criteria")
            or c.get("forbid_tool_call") is True
        )
        has_negative = bool(
            c.get("forbidden_literal_ids") is not None
            or c.get("forbidden_symbolic_placeholders") is not None
            or c.get("forbid_tool_call") is True
        )
        if not has_positive:
            errors.append(f"Caso '{cid}' sem critério positivo explícito (expected_tool, expected_args ou forbid_tool_call).")
        if not has_negative:
            errors.append(f"Caso '{cid}' sem critério negativo explícito (forbidden_literal_ids/placeholders ou forbid_tool_call).")

    frozen = dict(prereg)
    frozen["prereg_sha256"] = compute_prereg_hash(prereg)
    frozen["frozen_at"] = datetime.now(timezone.utc).isoformat()
    return (len(errors) == 0), errors, frozen


# %% [Célula 3: Salvaguardas S2 e S3 — Estatística Pareada (McNemar, Beta Posterior, pass^k) e Cálculo de Pontos]
def exact_mcnemar_pvalue(b_treat_only: int, c_ctrl_only: int) -> float:
    """
    Teste exato de McNemar unilateral para pares discordantes:
    b = casos onde Tratamento passou e Controle falhou.
    c = casos onde Controle passou e Tratamento falhou.
    Calcula P(X >= b | n = b + c, p = 0.5).
    """
    n = b_treat_only + c_ctrl_only
    if n == 0:
        return 1.0
    prob = 0.0
    for k in range(b_treat_only, n + 1):
        prob += math.comb(n, k) * (0.5 ** n)
    return round(min(1.0, prob), 6)


def beta_posterior_treatment_better(
    treat_successes: int,
    treat_total: int,
    ctrl_successes: int,
    ctrl_total: int,
    grid_points: int = 400,
) -> float:
    """
    Calcula numericamente P(p_treat > p_ctrl) com prior Beta(1, 1) uniforme em ambos os braços.
    """
    a1, b1 = 1 + max(0, treat_successes), 1 + max(0, treat_total - treat_successes)
    a0, b0 = 1 + max(0, ctrl_successes), 1 + max(0, ctrl_total - ctrl_successes)

    def log_beta_pdf(x: float, a: int, b: int) -> float:
        return (a - 1) * math.log(x) + (b - 1) * math.log(1.0 - x) - (
            math.lgamma(a) + math.lgamma(b) - math.lgamma(a + b)
        )

    step = 1.0 / grid_points
    xs = [(i + 0.5) * step for i in range(grid_points)]
    pdf1 = [math.exp(log_beta_pdf(x, a1, b1)) * step for x in xs]
    pdf0 = [math.exp(log_beta_pdf(x, a0, b0)) * step for x in xs]

    cdf0 = 0.0
    prob_better = 0.0
    for i in range(grid_points):
        prob_better += pdf1[i] * (cdf0 + 0.5 * pdf0[i])
        cdf0 += pdf0[i]

    return round(max(0.0, min(1.0, prob_better)), 4)


def compute_pass_at_k(case_sample_passes: List[Tuple[int, int]], k: int = 3) -> float:
    """
    Calcula a métrica de confiabilidade pass^k = (1/N) * sum_i (s_i / m_i)^k.
    """
    if not case_sample_passes:
        return 0.0
    vals = []
    for s_i, m_i in case_sample_passes:
        if m_i <= 0:
            continue
        vals.append((s_i / m_i) ** k)
    return round(sum(vals) / len(vals), 4) if vals else 0.0


def evaluate_paired_replication(
    paired_outcomes: List[Dict[str, Any]],
    k_samples: int = 1,
    model_name: Optional[str] = None,
    beta: float = 0.25,
    cost_ratio: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Salvaguarda S3 e S11: O código (e NUNCA o agente) calcula o resultado e os pontos da replicação
    ponderados pela severidade popperiana por tier (Low-Model-First).
    """
    n_cases = len(paired_outcomes)
    if n_cases == 0:
        return {
            "verdict": "inconclusive",
            "score_delta": 0.0,
            "reason": "Nenhum caso avaliado.",
        }

    m_info = get_model_tier_info(model_name)
    r = cost_ratio if cost_ratio is not None else m_info["cost_ratio"]
    tier = m_info["tier"]

    pass_points = severity_pass(r, beta=beta)
    fail_points = severity_fail(r, beta=beta)

    b_treat_only = 0
    c_ctrl_only = 0
    anti_regressions = 0
    contam_a = 0
    contam_b = 0
    ctrl_case_passed = 0
    treat_case_passed = 0

    ctrl_samples_tuples: List[Tuple[int, int]] = []
    treat_samples_tuples: List[Tuple[int, int]] = []

    for item in paired_outcomes:
        k = max(1, int(item.get("k_samples", k_samples)))
        c_pass_count = int(item.get("control_passes", 0))
        t_pass_count = int(item.get("treatment_passes", 0))
        ctrl_samples_tuples.append((c_pass_count, k))
        treat_samples_tuples.append((t_pass_count, k))

        # Critério estrito pass^k por caso: só aprova o caso se passar em TODAS as k amostras
        c_ok = (c_pass_count == k)
        t_ok = (t_pass_count == k)

        if c_ok:
            ctrl_case_passed += 1
        if t_ok:
            treat_case_passed += 1

        if t_ok and not c_ok:
            b_treat_only += 1
        elif c_ok and not t_ok:
            c_ctrl_only += 1

        if item.get("is_anti_case") and not t_ok:
            anti_regressions += 1

        contam_a += int(item.get("treatment_contamination_a", 0))
        contam_b += int(item.get("treatment_contamination_b", 0))

    ctrl_rate = round(ctrl_case_passed / n_cases, 4)
    treat_rate = round(treat_case_passed / n_cases, 4)
    delta_rate = round(treat_rate - ctrl_rate, 4)

    mcnemar_p = exact_mcnemar_pvalue(b_treat_only, c_ctrl_only)
    posterior_p = beta_posterior_treatment_better(
        treat_case_passed, n_cases, ctrl_case_passed, n_cases
    )
    pass_k_ctrl = compute_pass_at_k(ctrl_samples_tuples, k=k_samples)
    pass_k_treat = compute_pass_at_k(treat_samples_tuples, k=k_samples)

    # Regra determinística de pontuação (Salvaguarda S3 e S11):
    if contam_a > 0 or contam_b > 0:
        verdict = "replication_fail"
        score_delta = fail_points
        reason = (
            f"Reprovada por Contaminação no braço Tratamento "
            f"(Tipo A={contam_a}, Tipo B={contam_b}). Penalidade Popperiana LMF ({tier}, r={r}, β={beta}): {fail_points:+.2f} pts."
        )
    elif anti_regressions > 0:
        verdict = "replication_fail"
        score_delta = fail_points
        reason = (
            f"Reprovada por regressão/falso positivo em {anti_regressions} anti-caso(s) (Salvaguarda S5). "
            f"Penalidade Popperiana LMF ({tier}, r={r}, β={beta}): {fail_points:+.2f} pts."
        )
    elif c_ctrl_only > b_treat_only or delta_rate < 0:
        verdict = "replication_fail"
        score_delta = fail_points
        reason = (
            f"Braço Tratamento inferior ao Controle (Δ={delta_rate:+.1%}, b={b_treat_only}, c={c_ctrl_only}). "
            f"Penalidade Popperiana LMF ({tier}, r={r}, β={beta}): {fail_points:+.2f} pts."
        )
    elif (posterior_p >= 0.90 or mcnemar_p <= 0.10) and b_treat_only > c_ctrl_only and treat_rate >= 0.90:
        verdict = "replication_pass"
        score_delta = pass_points
        reason = (
            f"Replicação aprovada com superioridade pareada "
            f"(Tratamento={treat_rate:.1%} vs Controle={ctrl_rate:.1%}, P(Δ>0)={posterior_p:.3f}, "
            f"McNemar p={mcnemar_p:.4f}, zero regressão em anti-casos). Recompensa LMF ({tier}, r={r}, β={beta}): {pass_points:+.2f} pt."
        )
    else:
        verdict = "inconclusive"
        score_delta = 0.0
        reason = (
            f"Evidência inconclusiva (poder amostral insuficiente ou empate: "
            f"Tratamento={treat_rate:.1%}, Controle={ctrl_rate:.1%}, P(Δ>0)={posterior_p:.3f}). 0 pts."
        )

    return {
        "n_cases": n_cases,
        "k_samples": k_samples,
        "control_pass_rate": ctrl_rate,
        "treatment_pass_rate": treat_rate,
        "delta_pass_rate": delta_rate,
        "pass_at_k_control": pass_k_ctrl,
        "pass_at_k_treatment": pass_k_treat,
        "b_treatment_only": b_treat_only,
        "c_control_only": c_ctrl_only,
        "anti_case_regressions": anti_regressions,
        "contamination_type_a": contam_a,
        "contamination_type_b": contam_b,
        "mcnemar_p": mcnemar_p,
        "posterior_prob_treatment_better": posterior_p,
        "verdict": verdict,
        "score_delta": score_delta,
        "reason": reason,
    }


# %% [Célula 4: Leitura do Log Append-Only e Derivação de Estado do Livro-Razão e Memória Ativa]
def load_events(events_path: Path = DEFAULT_EVENTS_PATH) -> List[Dict[str, Any]]:
    if not events_path.exists():
        return []
    events: List[Dict[str, Any]] = []
    for line in events_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        events.append(json.loads(line))
    return events


def append_event(event: Dict[str, Any], events_path: Path = DEFAULT_EVENTS_PATH) -> Dict[str, Any]:
    events_path.parent.mkdir(parents=True, exist_ok=True)
    payload = dict(event)
    if "timestamp" not in payload:
        payload["timestamp"] = datetime.now(timezone.utc).isoformat()
    with open(events_path, "a", encoding="utf-8") as f:
        f.write(json.dumps(payload, ensure_ascii=False) + "\n")
    return payload


def compute_scientific_state(events: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    Reconstrói deterministicamente o estado científico completo a partir do log append-only:
    - Modos de falha (FM-*)
    - Hipóteses gerais (G-*)
    - Placar derivado, domínios independentes validados, famílias de modelos validadas e status epistemológico
    - Runs iniciados mas não concluídos (Salvaguarda S7 — Sem Gaveta)
    """
    failure_modes: Dict[str, Dict[str, Any]] = {}
    hypotheses: Dict[str, Dict[str, Any]] = {}
    audit_migrations: List[Dict[str, Any]] = []
    started_runs: Dict[str, Dict[str, Any]] = {}
    completed_run_ids: set = set()

    for ev in events:
        etype = ev.get("event_type")
        if etype == "failure_mode_registered":
            fmid = ev["failure_mode_id"]
            failure_modes[fmid] = {
                "failure_mode_id": fmid,
                "name": ev.get("name", fmid),
                "description": ev.get("description", ""),
            }
        elif etype == "audit_migration":
            audit_migrations.append(ev)
        elif etype == "hypothesis_registered":
            hid = ev["hypothesis_id"]
            hypotheses[hid] = {
                "hypothesis_id": hid,
                "legacy_ids": ev.get("legacy_ids", []),
                "failure_mode_id": ev.get("failure_mode_id", "FM-01"),
                "title": ev.get("title", ""),
                "general_statement": ev.get("general_statement", ""),
                "scope_conditions": ev.get("scope_conditions", ""),
                "mechanism": ev.get("mechanism", ""),
                "risky_prediction": ev.get("risky_prediction", ""),
                "anti_cases_requirement": ev.get("anti_cases_requirement", ""),
                "score": 0.0,
                "scores_by_tier": {"T0": 0.0, "T1": 0.0, "T2": 0.0, "T3": 0.0},
                "replications": [],
                "domains_passed": set(),
                "models_passed": set(),
                "tiers_passed": set(),
                "status": "🧪 HIPÓTESE EM TESTE",
            }
        elif etype == "run_started":
            rid = ev.get("run_id")
            if rid:
                started_runs[rid] = ev
        elif etype == "replication_event":
            rid = ev.get("run_id")
            if rid:
                completed_run_ids.add(rid)
            hid = ev.get("hypothesis_id")
            if hid in hypotheses:
                h = hypotheses[hid]
                delta = float(ev.get("score_delta", 0.0))
                h["score"] = round(h["score"] + delta, 2)
                h["replications"].append(ev)

                m_name = ev.get("model_name")
                t_info = get_model_tier_info(m_name)
                tier_key = str(ev.get("tier") or t_info["tier"])
                if tier_key in h["scores_by_tier"]:
                    h["scores_by_tier"][tier_key] = round(h["scores_by_tier"][tier_key] + delta, 2)

                if ev.get("verdict") == "replication_pass":
                    if ev.get("domain_id"):
                        h["domains_passed"].add(str(ev["domain_id"]))
                    if m_name:
                        h["models_passed"].add(str(m_name))
                    h["tiers_passed"].add(tier_key)

    # Determina beta adaptativo e regime atual do sistema (Salvaguarda S11)
    beta_val, regime_label, current_lei = compute_adaptive_beta(events)

    # Determina status epistemológico de cada hipótese (S3, S8, S11 e S12)
    for hid, h in hypotheses.items():
        score = h["score"]
        n_domains = len(h["domains_passed"])
        n_tiers = len(h["tiers_passed"])
        has_low_tier = any(t in h["tiers_passed"] for t in ("T0", "T1"))

        if score <= -4.0:
            h["status"] = "❌ X REFUTADA NO ESCOPO"
        elif score >= 8.0 and n_domains >= 3 and n_tiers >= 2 and has_low_tier:
            h["status"] = "🏆 TEORIA CONSOLIDADA"
        else:
            h["status"] = "🧪 HIPÓTESE EM TESTE"

    incomplete_runs = [
        r for rid, r in started_runs.items() if rid not in completed_run_ids
    ]

    return {
        "failure_modes": failure_modes,
        "hypotheses": hypotheses,
        "audit_migrations": audit_migrations,
        "incomplete_runs": incomplete_runs,
        "adaptive_beta": beta_val,
        "regime_label": regime_label,
        "current_lei": current_lei,
    }


# %% [Célula 5: Geradores Automáticos de Views (prompt_hypotheses_ledger.md e active_memory.xml)]
def render_ledger_markdown(state: Dict[str, Any]) -> str:
    """
    Gera o arquivo docs/prompt_hypotheses_ledger.md inteiramente a partir do estado calculado.
    """
    failure_modes = state["failure_modes"]
    hypotheses = state["hypotheses"]
    audit_migrations = state["audit_migrations"]
    incomplete_runs = state["incomplete_runs"]

    theories = [
        h for h in hypotheses.values() if h["status"] == "🏆 TEORIA CONSOLIDADA"
    ]
    in_testing = sorted(
        [h for h in hypotheses.values() if h["status"] == "🧪 HIPÓTESE EM TESTE"],
        key=lambda x: (x["score"], len(x["domains_passed"]), x["hypothesis_id"]),
        reverse=True,
    )
    refuted = [
        h for h in hypotheses.values() if h["status"] == "❌ X REFUTADA NO ESCOPO"
    ]

    lines: List[str] = [
        "<!-- GERADO AUTOMATICAMENTE POR Usefull_Skills/prompt_science/score.py A PARTIR DE events.jsonl -->",
        "<!-- PROIBIDO EDITAR O PLACAR OU STATUS MANUALMENTE (SALVAGUARDA S3) -->",
        "# Livro-Razão de Hipóteses Científicas de Prompts (Prompt Hypotheses Ledger — M-SPEM v2)",
        "",
        "> **Fonte Canônica Computável:** `Usefull_Skills/prompt_science/events.jsonl` ↔ Tabela `hypothesis_events` (PromptOps PostgreSQL).  ",
        "> **Regra de Ouro Operacional:** **1 Rodada = 1 Mutação ($\\Delta P$) = 1 Hipótese/Teoria** (Modo `CRIAR` ou Modo `APLICAR`).  ",
        "> **Proibição de Edição Manual de Pontos:** O agente nunca digita pontos; todo placar é derivado por `score.py` a partir de replicações pareadas (Controle vs. Tratamento) com pré-registro congelado (`sha256`).",
        "",
        "---",
        "",
        "## 1. Arquitetura em 3 Níveis e Taxonomia por Modo de Falha",
        "",
        "Para impedir que requisitos de negócio de um cliente virem hipóteses específicas (anti-pattern de *changelog de cliente*), toda intervenção é classificada em 3 níveis:",
        "",
        "| Nível | Natureza da Mudança | Onde Vive | Exemplo Prático |",
        "| :--- | :--- | :--- | :--- |",
        "| **Nível 0: Especificação do Cliente** | Dados factuais do tenant (telefones, horários, preços, nomes) | Prompt do cliente + Eval de regressão (parâmetro) | Telefone `(51) 3398-8088` da central Kravi |",
        "| **Nível 1: Instância / Adaptação Local** | Aplicação parametrizada de um princípio em um agente/API | Registro de replicação (`replication_event`) vinculado a uma `G-*` | Uso de `'@'` na API Situator (`H-04` $\\rightarrow$ instância de `G-PRIOR`) |",
        "| **Nível 2: Hipótese Geral (`G-*`)** | Princípio cognitivo/estrutural transferível entre domínios e clientes | Este Livro-Razão, organizado por **Modo de Falha (`FM-*`)** | `G-PRIOR`, `G-SYMB`, `G-PRECOND`, `G-AMBIG`, `G-FALLBACK`, `G-ASYM` |",
        "",
        "### Taxonomia Oficial de Modos de Falha (`FM-01` a `FM-07`)",
        "",
        "| Código | Modo de Falha | Descrição |",
        "| :---: | :--- | :--- |",
    ]

    for fmid, fm in sorted(failure_modes.items()):
        lines.append(f"| **`{fmid}`** | **{fm['name']}** | {fm['description']} |")

    lines.extend([
        "",
        "---",
        "",
        "## 2. Regras de Pontuação por Replicação Independente (Salvaguardas S1–S12)",
        "",
        "- **Unidade de Ponto = 1 Replicação Pareada Independente** (Controle $v_N$ vs. Tratamento $v_N + \\Delta P$, com pré-registro `sha256`, na temperatura de produção, critérios positivos e negativos + $\\ge 20\\%$ de anti-casos).",
        f"- **Severidade Adaptativa Low-Model-First (S11):** $\\beta = {state.get('adaptive_beta', 0.25):.2f}$ (Regime: `{state.get('regime_label', 'Brando')}` | LEI 10 rodadas: `{state.get('current_lei', 0.0):.0%}`).",
        "  - **Aprovação:** $\\text{pass}(r) = +1 / (1 + \\beta \\log_2 r)$ (T0=+1.00, T1=+0.67, T2=+0.50 no modo brando).",
        "  - **Falha:** $\\text{fail}(r) = -(2 + \\beta \\log_2 r)$ (T0=-2.00, T1=-2.50, T2=-3.00 no modo brando).",
        "- **Promoção a Teoria (`🏆 TEORIA CONSOLIDADA`):** Exige **`>= 8.0 pontos`**, **`>= 3 domínios distintos`**, **`>= 2 tiers OpenAI distintos`** e aprovação obrigatória em tier baixo (`T0` ou `T1`).",
        "- **Refutação de Escopo (`<= -4.0 pontos`):** Declarada **`❌ X REFUTADA NO ESCOPO`**, bloqueando o padrão no escopo/tier correspondente.",
        "",
        "---",
        "",
        "## 3. Painel de Frugalidade e Filosofia Low-Model-First (LMF)",
        "",
        f"- **Regime Atual do Controlador Anti-Preguiça:** `{state.get('regime_label', 'Brando (Padrão)')}` ($\\beta = {state.get('adaptive_beta', 0.25):.2f}$)",
        f"- **Lazy Escalation Index (LEI — últimas 10 rodadas):** **`{state.get('current_lei', 0.0):.1%}`** (Meta: $\\le 10\\%$)",
        "- **Escada Oficial de Tiers OpenAI:** `T0: nano` ($r=1$) $\\rightarrow$ `T1: mini` ($r=4$) $\\rightarrow$ `T2: gpt-4o` ($r=16$) $\\rightarrow$ `T3: reasoning` ($r=32\\dots64$).",
        "- **Suficiência Léxica de Produção:** O menor tier que atinge o Quality Gate ($\\ge 90\\%$, zero contaminação e $100\\%$ anti-casos) vence automaticamente.",
        "",
        "---",
        "",
        "## 4. Auditoria Epistemológica e Migração Histórica (`T-01` $\\rightarrow$ `G-SYMB` + `G-FEWSHOT-STRUCT` + `G-COD`)",
        "",
    ])

    for am in audit_migrations:
        lines.append(f"> [!IMPORTANT]")
        lines.append(f"> **Registro de Auditoria (`{am.get('legacy_id')}`):** {am.get('summary')}")
        lines.append("")

    lines.extend([
        "---",
        "",
        "## 5. Placar Consolidado (Gerado por Código — `score.py`)",
        "",
        "### 🏆 5.1. Teorias Consolidadas (`>= 8 pts`, `>= 3 domínios`, `>= 2 tiers OpenAI`)",
        "",
    ])

    if not theories:
        lines.append(
            "*Nenhuma hipótese atingiu ainda os critérios simultâneos de Teoria Consolidada (`>= 8 pts` + `>= 3 domínios independentes` + `>= 2 tiers OpenAI distintos` com Robustez Descendente em T0/T1). Suas instâncias encontram-se no Ranking de Hipóteses em Teste abaixo.*"
        )
        lines.append("")
    else:
        for t in theories:
            domains_str = ", ".join(sorted(t["domains_passed"])) or "nenhum"
            tiers_str = ", ".join(sorted(t.get("tiers_passed", []))) or "nenhum"
            lines.append(
                f"- **`{t['hypothesis_id']}` — {t['title']}** | Score: **`{t['score']:+.2f} pts`** | Domínios: `{domains_str}` | Tiers: `{tiers_str}`"
            )
        lines.append("")

    lines.extend([
        "### 🧪 5.2. Ranking de Hipóteses Gerais em Teste (`G-*`)",
        "",
        "| Posição | ID Geral | Legado | Modo de Falha | Hipótese Geral (Resumo) | Score Ponderado | T0 / T1 / T2 / T3 | Domínios | Tiers | Status |",
        "| :---: | :---: | :---: | :---: | :--- | :---: | :---: | :---: | :---: | :---: |",
    ])

    for idx, h in enumerate(in_testing, start=1):
        leg = ", ".join(h["legacy_ids"]) if h["legacy_ids"] else "—"
        doms = f"{len(h['domains_passed'])} ({', '.join(sorted(h['domains_passed']))})" if h["domains_passed"] else "0"
        s_by_t = h.get("scores_by_tier", {})
        tiers_breakdown = f"`{s_by_t.get('T0', 0):+.1f}` / `{s_by_t.get('T1', 0):+.1f}` / `{s_by_t.get('T2', 0):+.1f}` / `{s_by_t.get('T3', 0):+.1f}`"
        tiers_str = ", ".join(sorted(h.get("tiers_passed", []))) if h.get("tiers_passed") else "—"
        lines.append(
            f"| **{idx}º** | **`{h['hypothesis_id']}`** | `{leg}` | `{h['failure_mode_id']}` | **{h['title']}** | **`{h['score']:+.2f} pt(s)`** | {tiers_breakdown} | {doms} | `{tiers_str}` | {h['status']} |"
        )

    lines.extend(["", "#### Cartões Detalhados das Hipóteses Gerais (`G-*`):", ""])

    for h in in_testing:
        leg = ", ".join(h["legacy_ids"]) if h["legacy_ids"] else "—"
        lines.extend([
            f"##### `{h['hypothesis_id']}` (Legado: `{leg}`) — {h['title']}",
            f"- **Modo de Falha:** `{h['failure_mode_id']}` ({failure_modes.get(h['failure_mode_id'], {}).get('name', '')})",
            f"- **Pontuação Derivada:** **`{h['score']:+.2f} ponto(s)`** | **Domínios Independentes:** `{len(h['domains_passed'])}/3` | **Tiers:** `{len(h.get('tiers_passed', []))}/2`",
            f"- **Enunciado Geral (Livre de Cliente):** {h['general_statement']}",
            f"- **Condições de Escopo:** {h['scope_conditions']}",
            f"- **Mecanismo Cognitivo (Hipotético):** {h['mechanism']}",
            f"- **Predição Arriscada:** {h['risky_prediction']}",
            f"- **Requisito de Anti-Casos (S5):** {h['anti_cases_requirement']}",
            "- **Instâncias de Nível 1 (Replicações Registradas):**",
        ])
        if not h["replications"]:
            lines.append("  - *Nenhuma replicação pareada executada ainda (aguardando Rodada APLICAR/CRIAR).*")
        else:
            for rep in h["replications"]:
                s_delta = float(rep.get("score_delta", 0.0))
                lines.append(
                    f"  - `[Domínio: {rep.get('domain_id')}]` Modelo `{rep.get('model_name')}` (temp `{rep.get('temperature')}`), "
                    f"$n={rep.get('n_cases')}\\times k={rep.get('k_samples')}$: "
                    f"Controle `{rep.get('control_pass_rate', 0)*100:.1f}%` vs Tratamento `{rep.get('treatment_pass_rate', 0)*100:.1f}%` "
                    f"($P(\\Delta>0)={rep.get('posterior_prob_treatment_better')}$, McNemar $p={rep.get('mcnemar_p')}$) "
                    f"$\\rightarrow$ **`{rep.get('verdict')}` (`{s_delta:+.2f} pt`)**. {rep.get('notes', '')}"
                )
        lines.append("")

    lines.extend([
        "---",
        "",
        "### ❌ 5.3. Hipóteses Refutadas no Escopo (`<= -4 pontos` — Bloqueio de Escopo)",
        "",
    ])

    for r in refuted:
        leg = ", ".join(r["legacy_ids"]) if r["legacy_ids"] else "—"
        lines.extend([
            f"#### `{r['hypothesis_id']}` (Legado: `{leg}`) — ❌ X REFUTADA NO ESCOPO: {r['title']}",
            f"- **Modo de Falha:** `{r['failure_mode_id']}` | **Pontuação Final:** **`{r['score']:+.2f} pontos`**",
            f"- **Escopo do Bloqueio:** {r['scope_conditions']}",
            f"- **Causa Raiz:** {r['mechanism']}",
        ])
        for rep in r["replications"]:
            lines.append(
                f"- **Evidência Empírica (`{rep.get('domain_id')}`, `{rep.get('model_name')}`):** {rep.get('notes', '')} (Ref: `{rep.get('evidence_ref', '')}`)"
            )
        lines.append("")

    lines.extend([
        "---",
        "",
        "### 🗂️ 4.4. Registro de Execuções Incompletas / Abortadas (Salvaguarda S7 — Sem Gaveta)",
        "",
    ])
    if not incomplete_runs:
        lines.append("- *Zero execuções incompletas ou omitidas.*")
    else:
        for ir in incomplete_runs:
            lines.append(
                f"- ⚠️ `run_id={ir.get('run_id')}` | Hipótese `{ir.get('hypothesis_id')}` | Domínio `{ir.get('domain_id')}` | Iniciado em `{ir.get('timestamp')}` (Sem fechamento)."
            )

    lines.append("")
    return "\n".join(lines)


def render_active_memory_xml(state: Dict[str, Any]) -> str:
    """
    Gera o arquivo active_memory.xml sincronizado com o estado científico:
    - Regras IMUTAVEL: apenas invariantes arquiteturais e bloqueios de hipóteses refutadas (G-LIT-ID / H-01).
    - Regras MUTAVEL: hipóteses gerais G-* com >= +1 replicação, explicitando que estão em validação experimental.
    """
    hypotheses = state["hypotheses"]
    in_testing_positive = sorted(
        [
            h
            for h in hypotheses.values()
            if h["status"] == "🧪 HIPÓTESE EM TESTE" and h["score"] >= 1
        ],
        key=lambda x: (x["score"], x["hypothesis_id"]),
        reverse=True,
    )

    xml_lines: List[str] = [
        '<memoria_ativa versao="2.0" escopo="prompts_de_clientes_tabela_prompts" gerada_por="prompt_science/score.py">',
        "",
        "  <regras_de_geracao>",
        "    <!-- Regras IMUTAVEIS: Invariantes estruturais e bloqueios de escopo refutados -->",
        '    <regra tipo="IMUTAVEL" id="R001">',
        "      Todo prompt de cliente deve declarar explicitamente persona, contexto,",
        "      formato de output e critério de encerramento.",
        "    </regra>",
        '    <regra tipo="IMUTAVEL" id="R002">',
        "      Estrutura de output sempre em XML ou Markdown conforme padrão",
        "      da empresa. Nunca misturar os dois no mesmo bloco.",
        "    </regra>",
        '    <regra tipo="IMUTAVEL" id="R003_T01" escopo_refutado="G-LIT-ID" origem="docs/prompt_hypotheses_ledger.md#G-LIT-ID">',
        "      Proibição de IDs Literais de Sessão (Escopo Refutado G-LIT-ID / H-01; decomposto em G-SYMB + G-FEWSHOT-STRUCT + G-COD): Em prompts",
        "      com tool calling que manipulam chaves dinâmicas de sessão/tenant (userId, accountId, unitId),",
        "      é proibido inserir IDs numéricos literais de casos antigos em exemplos ou regras.",
        "    </regra>",
        "    <!-- Regras MUTAVEIS: Hipóteses Gerais (G-*) em validação multi-domínio -->",
    ]

    for idx, h in enumerate(in_testing_positive, start=4):
        hid = h["hypothesis_id"]
        leg = "/".join(h["legacy_ids"]) if h["legacy_ids"] else hid
        xml_lines.extend([
            f'    <regra tipo="MUTAVEL" id="R{idx:03d}_{hid.replace("-", "_")}" status_cientifico="em_teste_score_{h["score"]:.2f}pt" legado="{leg}" ultima_atualizacao="2026-10-28">',
            f"      [{hid} | {h['score']:+.2f} pt(s) | {len(h['domains_passed'])} domínio(s)] {h['title']}: {h['general_statement']}",
            "    </regra>",
        ])

    xml_lines.extend([
        "  </regras_de_geracao>",
        "",
        "  <padroes_de_briefing>",
        '    <padrao id="P001" frequencia="alta">',
        '      Agentes multicanal (WhatsApp em Prompt_Text, Voz/Retell em "Ligação/txt",',
        '      Follow-Up em prompt_fup e Instagram em "Prompt Insta") que exigem mensagens',
        "      curtas, humanizadas e acionamento silencioso de ferramentas MCP via SSE.",
        "    </padrao>",
        "  </padroes_de_briefing>",
        "",
        "  <erros_registrados>",
        '    <erro id="E001" status="aberto" data="2026-10-20" ref_hipotese="G-LIT-ID/H-01">',
        "      Seção afetada: &lt;few_shot_declarado&gt; e regras de tools.",
        "      Descrição: Inserir exemplos reais de casos antigos com IDs literais (ex: accountId=1277,",
        "      userId=275983, unitId=15799).",
        "      Causa raiz: Anchoring bias no mecanismo de Self-Attention do LLM, causando vazamento",
        "      cruzado de dados entre moradores/clientes (Contaminação Tipo A).",
        "    </erro>",
        '    <erro id="E002" status="aberto" data="2026-10-20" ref_hipotese="G-PRECOND/REF-01">',
        "      Seção afetada: &lt;variaveis&gt; e &lt;chamada_ferramenta&gt;.",
        '      Descrição: Modelo enviar o nome textual do placeholder ("singleAccountId", "unitId") como argumento',
        "      da tool quando o histórico está truncado sem o retorno prévio da tool de identificação (Contaminação Tipo B).",
        "      Causa raiz: Ausência de cláusula de pré-condição e re-hidratação silenciosa (G-PRECOND) combinada ao uso de variáveis simbólicas (G-SYMB).",
        "    </erro>",
        '    <erro id="E003" status="resolvido" data="2026-10-28" ref_hipotese="AUDITORIA-M-SPEM-V2">',
        "      Seção afetada: Avaliador de experimentos e Livro-Razão.",
        "      Descrição: Avaliar casos apenas pela ausência de IDs proibidos (critério só negativo),",
        "      promovendo hipóteses que enviaram placeholders simbólicos crus ou sem testar anti-casos de falso positivo.",
        "      Causa raiz: Conflito de interesse quando o mesmo agente propõe, testa, julga e pontua manualmente.",
        "    </erro>",
        "  </erros_registrados>",
        "",
        "  <preferencias>",
        '    <preferencia tipo="tom" confirmada="sim">',
        "      Direto, técnico, sem rodeios na especificação das regras; empático, conciso e natural na fala voltada ao cliente final (limite de até 200 caracteres por balão no WhatsApp).",
        "    </preferencia>",
        '    <preferencia tipo="markdown" confirmada="nao">',
        "      Headers H2 para seções apenas quando o prompt for puramente Markdown; evitar misturar com blocos XML.",
        "    </preferencia>",
        '    <preferencia tipo="xml" confirmada="sim">',
        "      Tags semânticas em snake_case ou CamelCase padronizado (&lt;GlobalSettings&gt;, &lt;variaveis&gt;, &lt;persona&gt;, &lt;ferramentas_MCP&gt;, &lt;few_shot_declarado&gt;) com atributos para metadados.",
        "    </preferencia>",
        '    <preferencia tipo="cadeias_de_pensamento" confirmada="sim">',
        "      Chain of Draft (CoD) interno (&lt;raciocinio_interno_cod&gt;) estritamente conectado à resolução de variáveis e decisão da chamada de ferramenta ou output, nunca decorativo ou flutuante.",
        "    </preferencia>",
        "  </preferencias>",
        "",
        "  <melhorias_propostas>",
        '    <melhoria id="M001" status="pendente" data="2026-10-28">',
        "      Executar replicações pareadas de G-SYMB, G-PRIOR e G-PRECOND em pelo menos 2 novos domínios e 1 família adicional de modelo para qualificação a Teoria Consolidada.",
        "    </melhoria>",
        "  </melhorias_propostas>",
        "",
        "</memoria_ativa>",
        "",
    ])
    return "\n".join(xml_lines)


def regenerate_all_views(
    events_path: Path = DEFAULT_EVENTS_PATH,
    ledger_path: Path = DEFAULT_LEDGER_PATH,
    active_memory_path: Path = DEFAULT_ACTIVE_MEMORY_PATH,
) -> Dict[str, Any]:
    events = load_events(events_path)
    state = compute_scientific_state(events)
    ledger_md = render_ledger_markdown(state)
    memory_xml = render_active_memory_xml(state)

    ledger_path.parent.mkdir(parents=True, exist_ok=True)
    ledger_path.write_text(ledger_md, encoding="utf-8")

    active_memory_path.parent.mkdir(parents=True, exist_ok=True)
    active_memory_path.write_text(memory_xml, encoding="utf-8")

    return {
        "events_count": len(events),
        "hypotheses_count": len(state["hypotheses"]),
        "ledger_path": str(ledger_path),
        "active_memory_path": str(active_memory_path),
        "scores": {hid: h["score"] for hid, h in state["hypotheses"].items()},
    }


# %% [Célula 6: Interface de Linha de Comando (CLI)]
def main() -> None:
    parser = argparse.ArgumentParser(
        description="Motor Determinístico de Pontuação e Governança Científica de Prompts (M-SPEM v2)"
    )
    parser.add_argument(
        "--render",
        action="store_true",
        help="Regenera docs/prompt_hypotheses_ledger.md e active_memory.xml a partir de events.jsonl",
    )
    parser.add_argument(
        "--validate-prereg",
        type=str,
        help="Valida e congela um arquivo JSON de pré-registro (Salvaguardas S1 e S5)",
    )
    parser.add_argument(
        "--lint-hypothesis",
        type=str,
        help="Executa o Teste do Cliente Apagado (S9) em um JSON {'hypothesis_id', 'title', 'general_statement', 'scope_conditions'}",
    )
    args = parser.parse_args()

    if args.lint_hypothesis:
        payload = json.loads(args.lint_hypothesis)
        ok, violations = lint_hypothesis_generality(
            hypothesis_id=payload.get("hypothesis_id", ""),
            title=payload.get("title", ""),
            general_statement=payload.get("general_statement", ""),
            scope_conditions=payload.get("scope_conditions", ""),
        )
        print(json.dumps({"passed": ok, "violations": violations}, ensure_ascii=False, indent=2))
        sys.exit(0 if ok else 1)

    if args.validate_prereg:
        prereg_path = Path(args.validate_prereg)
        prereg_data = json.loads(prereg_path.read_text(encoding="utf-8"))
        ok, errors, frozen = validate_and_freeze_prereg(prereg_data)
        if ok:
            prereg_path.write_text(json.dumps(frozen, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({"passed": ok, "errors": errors, "prereg_sha256": frozen.get("prereg_sha256")}, ensure_ascii=False, indent=2))
        sys.exit(0 if ok else 1)

    res = regenerate_all_views()
    print(json.dumps(res, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
