from __future__ import annotations

import ast
import logging
import re
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from hashlib import sha256
from itertools import cycle, islice
from pathlib import Path
import shutil
from typing import Any, Dict, Iterable, List, Optional

import pandas as pd
from rdkit import Chem
from rdkit import RDLogger
from openai import OpenAI

from Molecular_Space_Definition.scripts.common.chemistry_utils import (
    canonicalize_smiles,
    classify_electrolyte_family,
)

from Literature_Mining.molecule_extraction.src.config import (
    SILICONFLOW_BASE_URL,
    get_siliconflow_api_key,
    load_api_keys,
)
from Literature_Mining.molecule_extraction.src.llm_siliconflow import (
    call_siliconflow_text,
    safe_parse_json_array,
)

from .config import GenerationConfig
from .io_utils import append_jsonl, mkdir_path, path_exists, read_jsonl, resolve_io_path, write_json, write_jsonl
from .progress import ProgressBar
from .prompt_builder import build_generation_prompt
from .space_data import load_seed_dataset_with_smiles_clusters


logger = logging.getLogger(__name__)


def create_chat_client(
    provider: str = "siliconflow",
    base_url: Optional[str] = None,
    api_key_env: Optional[str] = None,
) -> OpenAI:
    provider_key = str(provider or "siliconflow").strip().lower()
    if api_key_env:
        import os

        api_key = os.environ.get(api_key_env, "")
        if not api_key:
            raise RuntimeError(f"LLM API key not found in environment variable {api_key_env}.")
    elif provider_key == "siliconflow":
        api_key = get_siliconflow_api_key(load_api_keys())
    else:
        import os

        env_name = f"{provider_key.upper()}_API_KEY"
        api_key = os.environ.get(env_name, "")
        if not api_key:
            raise RuntimeError(f"LLM API key not found. Set {env_name} or pass llm_api_key_env.")

    endpoint = base_url or (SILICONFLOW_BASE_URL if provider_key == "siliconflow" else None)
    if not endpoint:
        raise RuntimeError(f"LLM base URL is required for provider '{provider_key}'.")
    return OpenAI(api_key=api_key, base_url=endpoint)


def call_chat_text(
    client: OpenAI,
    model: str,
    system_prompt: str,
    user_prompt: str,
    temperature: float = 0.1,
    max_tokens: int = 2048,
    timeout: Optional[float] = None,
    extra_body: Optional[Dict[str, Any]] = None,
) -> str:
    return call_siliconflow_text(
        client=client,
        model=model,
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        temperature=temperature,
        max_tokens=max_tokens,
        timeout=timeout,
        extra_body=extra_body,
    )


@dataclass
class BatchTask:
    batch_id: str
    strategy_key: str
    target_cluster: int
    round_index: int
    batch_index: int
    seed_batch: List[Dict[str, Any]]
    prompt_target_count: int
    diversity_focus: str = ""


@dataclass
class BatchResult:
    task: BatchTask
    prompt_digest: str
    parsed: List[Dict[str, Any]]
    attempt: int
    elapsed_sec: float = 0.0
    raw_char_count: int = 0
    error: Optional[str] = None


def _prompt_hash(prompt: str) -> str:
    return sha256(prompt.encode("utf-8")).hexdigest()[:16]


def _sanitize_batch_id(value: str) -> str:
    return "".join(ch if ch.isalnum() or ch in {"_", "-"} else "_" for ch in value)


def _raw_path(config: GenerationConfig) -> Path:
    return config.output_dir / "raw" / "candidates_raw.jsonl"


def _success_log_path(config: GenerationConfig) -> Path:
    return config.output_dir / "checkpoints" / "llm_success_batches.jsonl"


def _failure_log_path(config: GenerationConfig) -> Path:
    return config.output_dir / "llm_logs" / "failures" / "failed_batches.jsonl"


def _append_jsonl_locked(record: Dict[str, Any], path: Path, write_lock: Optional[threading.Lock] = None) -> None:
    if write_lock is None:
        append_jsonl(record, path)
        return
    with write_lock:
        append_jsonl(record, path)


def _wait_for_llm_rate_slot(config: GenerationConfig, rate_lock: Optional[threading.Lock], rate_state: Optional[Dict[str, float]]) -> None:
    interval = max(0.0, float(config.llm_rate_limit_sec))
    if interval <= 0.0 or rate_lock is None or rate_state is None:
        return
    with rate_lock:
        now = time.monotonic()
        next_allowed = float(rate_state.get("next_allowed", 0.0))
        wait_sec = max(0.0, next_allowed - now)
        if wait_sec > 0:
            time.sleep(wait_sec)
            now = time.monotonic()
        rate_state["next_allowed"] = now + interval


def _load_success_batch_ids(config: GenerationConfig) -> set[str]:
    if not config.resume:
        return set()
    return {
        str(row.get("batch_id"))
        for row in read_jsonl(_success_log_path(config))
        if row.get("status") == "success" and row.get("batch_id")
    }


def _namespace_index(batch_namespace: str) -> int:
    match = re.match(r"refill(\d+)", str(batch_namespace or ""))
    return int(match.group(1)) if match else 0


def _load_existing_raw_records(config: GenerationConfig) -> List[Dict[str, Any]]:
    return read_jsonl(_raw_path(config)) if config.resume else []


def _read_raw_records(config: GenerationConfig) -> List[Dict[str, Any]]:
    return read_jsonl(_raw_path(config))


def _seed_usage_counts(raw_records: List[Dict[str, Any]]) -> Counter[str]:
    counts: Counter[str] = Counter()
    for row in raw_records:
        values = row.get("source_seed_ids", [])
        if isinstance(values, str):
            values = [values]
        if not isinstance(values, (list, tuple, set)):
            continue
        for value in values:
            seed_id = str(value).strip()
            if seed_id:
                counts[seed_id] += 1
    return counts


def _canonicalize_quiet(smiles: str) -> Optional[str]:
    RDLogger.DisableLog("rdApp.error")
    try:
        return canonicalize_smiles(smiles)
    finally:
        RDLogger.EnableLog("rdApp.error")


def _get_llm_raw_dedup_sets(
    config: GenerationConfig,
    raw_records_for_resume: List[Dict[str, Any]],
    seeds_df: pd.DataFrame,
) -> tuple[set[str], set[str]]:
    seen_attr = "_llm_raw_dedup_seen_canonical"
    seed_attr = "_llm_raw_dedup_seed_canonical"
    seen_count_attr = "_llm_raw_dedup_seen_source_count"

    if not hasattr(config, seed_attr):
        seed_canonical: set[str] = set()
        if "smiles_canonical" in seeds_df.columns:
            seed_canonical = set(seeds_df["smiles_canonical"].dropna().astype(str).tolist())
        setattr(config, seed_attr, seed_canonical)

    seen_canonical = getattr(config, seen_attr, None)
    seen_source_count = int(getattr(config, seen_count_attr, -1))
    if seen_canonical is None or seen_source_count > len(raw_records_for_resume):
        seen_canonical = set()
        start_index = 0
    else:
        start_index = max(seen_source_count, 0)

    for row in raw_records_for_resume[start_index:]:
        raw_smiles = str(row.get("new_smiles", "")).strip()
        if not raw_smiles:
            continue
        canonical = _canonicalize_quiet(raw_smiles)
        if canonical:
            seen_canonical.add(canonical)

    setattr(config, seen_attr, seen_canonical)
    setattr(config, seen_count_attr, len(raw_records_for_resume))
    return seen_canonical, getattr(config, seed_attr)


def _reset_llm_runtime_outputs(config: GenerationConfig) -> None:
    if getattr(config, "_llm_runtime_reset_done", False):
        return
    for path in [
        _raw_path(config),
        _success_log_path(config),
        _failure_log_path(config),
    ]:
        if path_exists(path):
            path.unlink()
    for path in [
        config.output_dir / "llm_logs" / "prompts",
        config.output_dir / "llm_logs" / "responses",
    ]:
        if path_exists(path):
            shutil.rmtree(resolve_io_path(path), ignore_errors=True)
        mkdir_path(path)
    config._llm_runtime_reset_done = True


def _allocate_integer_quotas(
    total: int,
    weights: Dict[int, float],
    ensure_minimum_one: bool = False,
) -> Dict[int, int]:
    keys = list(weights)
    quotas = {key: 0 for key in keys}
    if total <= 0 or not keys:
        return quotas

    remaining = total
    if ensure_minimum_one and total >= len(keys):
        for key in keys:
            quotas[key] = 1
        remaining -= len(keys)

    if remaining <= 0:
        return quotas

    cleaned_weights = {key: max(float(weights.get(key, 0.0)), 0.0) for key in keys}
    weight_sum = sum(cleaned_weights.values())
    if weight_sum <= 0:
        cleaned_weights = {key: 1.0 for key in keys}
        weight_sum = float(len(keys))

    exact = {key: remaining * cleaned_weights[key] / weight_sum for key in keys}
    floors = {key: int(exact[key]) for key in keys}
    for key in keys:
        quotas[key] += floors[key]

    leftover = remaining - sum(floors.values())
    remainders = sorted(
        ((exact[key] - floors[key], key) for key in keys),
        key=lambda item: (-item[0], item[1]),
    )
    for _, key in remainders[:leftover]:
        quotas[key] += 1
    return quotas


def _allocate_cluster_raw_targets(
    strategy_rule: Dict[str, Any],
    seeds_df: pd.DataFrame,
    target_raw_count: int,
) -> Dict[int, int]:
    cluster_weights = {
        int(cluster_id): float(
            len(seeds_df[seeds_df["smiles_transformer_cluster_label"] == int(cluster_id)])
        )
        for cluster_id in strategy_rule["target_clusters"]
    }
    return _allocate_integer_quotas(
        total=target_raw_count,
        weights=cluster_weights,
        ensure_minimum_one=target_raw_count >= len(cluster_weights),
    )


def _write_prompt_and_response(
    config: GenerationConfig,
    batch_id: str,
    prompt: str,
    raw_response: str,
    parsed: List[Dict[str, Any]],
    attempt: int,
    prompt_digest: str,
) -> None:
    safe_id = _sanitize_batch_id(batch_id)
    prompt_path = config.output_dir / "llm_logs" / "prompts" / f"{safe_id}.txt"
    response_path = config.output_dir / "llm_logs" / "responses" / f"{safe_id}_attempt{attempt}.json"
    try:
        mkdir_path(prompt_path.parent)
        mkdir_path(response_path.parent)
        with open(resolve_io_path(prompt_path), "w", encoding="utf-8") as handle:
            handle.write(prompt)
        write_json(
            {
                "batch_id": batch_id,
                "attempt": attempt,
                "model": config.default_model,
                "prompt_hash": prompt_digest,
                "raw_response": raw_response,
                "parsed_records": parsed,
            },
            response_path,
        )
    except Exception as exc:
        logger.warning("Could not write LLM prompt/response log for batch %s: %s", batch_id, exc)


def _call_llm_with_retry(
    client: Any,
    prompt: str,
    batch_id: str,
    config: GenerationConfig,
    write_lock: Optional[threading.Lock] = None,
    rate_lock: Optional[threading.Lock] = None,
    rate_state: Optional[Dict[str, float]] = None,
) -> tuple[str, List[Dict[str, Any]], int]:
    prompt_digest = _prompt_hash(prompt)
    last_error: Optional[Exception] = None
    max_attempts = max(1, config.llm_max_retries + 1)

    for attempt in range(1, max_attempts + 1):
        started_at = time.monotonic()
        try:
            _wait_for_llm_rate_slot(config, rate_lock, rate_state)
            raw = call_chat_text(
                client=client,
                model=config.default_model,
                system_prompt="You are a careful computational chemist.",
                user_prompt=prompt,
                temperature=config.llm_temperature,
                max_tokens=config.llm_max_tokens,
                timeout=max(1.0, float(config.llm_timeout_sec)),
                extra_body={"enable_thinking": config.llm_enable_thinking},
            )
            elapsed_sec = time.monotonic() - started_at
            parsed = safe_parse_json_array(raw)
            _write_prompt_and_response(config, batch_id, prompt, raw, parsed, attempt, prompt_digest)
            if parsed:
                logger.info(
                    "LLM batch %s attempt %d returned in %.1fs: prompt_chars=%d response_chars=%d parsed=%d max_tokens=%d thinking=%s.",
                    batch_id,
                    attempt,
                    elapsed_sec,
                    len(prompt),
                    len(raw),
                    len(parsed),
                    config.llm_max_tokens,
                    config.llm_enable_thinking,
                )
                return raw, parsed, attempt
            last_error = ValueError("LLM response contained no parseable JSON objects.")
        except Exception as exc:
            last_error = exc
            elapsed_sec = time.monotonic() - started_at

        _append_jsonl_locked(
            {
                "batch_id": batch_id,
                "attempt": attempt,
                "model": config.default_model,
                "prompt_hash": prompt_digest,
                "status": "failed_attempt",
                "error": str(last_error),
                "elapsed_sec": round(elapsed_sec, 3),
                "prompt_char_count": len(prompt),
                "max_tokens": config.llm_max_tokens,
                "timeout_sec": config.llm_timeout_sec,
                "enable_thinking": config.llm_enable_thinking,
            },
            _failure_log_path(config),
            write_lock,
        )
        if attempt < max_attempts:
            time.sleep(max(0.0, config.llm_retry_base_sec) * attempt)

    raise RuntimeError(f"LLM batch {batch_id} failed after {max_attempts} attempts: {last_error}")


def _build_seed_pool(df: pd.DataFrame, target_cluster: int) -> pd.DataFrame:
    cluster_col = "smiles_transformer_cluster_label"
    if cluster_col in df.columns:
        subset = df[df[cluster_col].astype(int) == int(target_cluster)].copy()
        if not subset.empty:
            return subset
    return df.copy()


def _generated_anchor_rows(
    prompt_feedback: Optional[Dict[str, Any]],
    strategy_key: str,
    target_cluster: int,
) -> List[Dict[str, Any]]:
    if not prompt_feedback:
        return []
    rows: List[Dict[str, Any]] = []
    for idx, smiles in enumerate(prompt_feedback.get("seed_anchor_smiles", []) or [], start=1):
        canonical = canonicalize_smiles(str(smiles))
        if not canonical:
            continue
        rows.append(
            {
                "analysis_id": f"generated_anchor_{strategy_key}_{int(target_cluster)}_{idx:03d}",
                "smiles_canonical": canonical,
                "electrolyte_family": classify_electrolyte_family(canonical),
                "smiles_transformer_cluster_label": int(target_cluster),
                "generated_anchor": True,
            }
        )
    return rows


def _mix_generated_anchors(
    seed_rows: List[Dict[str, Any]],
    prompt_feedback: Optional[Dict[str, Any]],
    strategy_key: str,
    target_cluster: int,
) -> List[Dict[str, Any]]:
    anchors = _generated_anchor_rows(prompt_feedback, strategy_key, target_cluster)
    if not anchors:
        return seed_rows
    mixed: List[Dict[str, Any]] = []
    max_len = max(len(seed_rows), len(anchors))
    for idx in range(max_len):
        if idx < len(anchors):
            mixed.append(anchors[idx])
        if idx < len(seed_rows):
            mixed.append(seed_rows[idx])
    return mixed


def _make_batch_tasks(
    strategy_key: str,
    target_cluster: int,
    seed_rows: List[Dict[str, Any]],
    target_raw_count: int,
    config: GenerationConfig,
) -> Iterable[BatchTask]:
    batch_size = max(1, config.prompt_seed_batch_size)
    prompt_cap = max(1, config.max_candidates_per_prompt)
    batches = [seed_rows[i : i + batch_size] for i in range(0, len(seed_rows), batch_size)]
    if not batches or target_raw_count <= 0:
        return []

    tasks: List[BatchTask] = []
    remaining = int(target_raw_count)
    for round_index in range(1, max(1, config.max_llm_rounds) + 1):
        for batch_index, batch in enumerate(batches, start=1):
            if remaining <= 0:
                return tasks
            prompt_target = min(prompt_cap, remaining)
            batch_id = f"{strategy_key}_c{int(target_cluster):02d}_r{round_index:03d}_b{batch_index:04d}"
            tasks.append(
                BatchTask(
                    batch_id=batch_id,
                    strategy_key=strategy_key,
                    target_cluster=int(target_cluster),
                    round_index=round_index,
                    batch_index=batch_index,
                    seed_batch=batch,
                    prompt_target_count=prompt_target,
                    diversity_focus=_diversity_focus(strategy_key, round_index, batch_index, config),
                )
            )
            remaining -= prompt_target
    return tasks


def _diversity_focus(strategy_key: str, round_index: int, batch_index: int, config: GenerationConfig) -> str:
    if not getattr(config, "llm_diversity_focus", True):
        return ""
    depth = _strategy_depth_from_key(strategy_key)
    focus_bank = {
        "local": [
            "single-site substitution away from the seed's most fluorinated carbon",
            "small chain-length or branching isomer changes while retaining the main functional group",
            "move fluorine placement to a different carbon or adjacent linker",
            "swap open-chain/ring-adjacent placement without copying seed connectivity",
        ],
        "boundary": [
            "bridge two seed-like motifs using a different heteroatom position",
            "change carbonate/ether/ester connectivity order while staying neutral",
            "combine one compact fluorinated tail with one oxygen-rich linker",
            "use positional isomers that cross toward neighboring cluster motifs",
        ],
        "frontier": [
            "try less common but realistic fluorinated sulfone, nitrile, phosphate, or carbonate-adjacent motifs",
            "alter scaffold topology rather than only extending alkyl length",
            "probe compact high-fluorine motifs with a different heteroatom environment",
            "explore low-density electrolyte-like motifs while keeping single-component neutral SMILES",
            "move away from close seed analogs toward cluster-edge variants with moderate novelty",
        ],
        "open": [
            "sample a plausible sparse-space scaffold family using seeds only as context",
            "try a neutral fluorinated electrolyte motif that could sit between known clusters",
            "change both scaffold topology and fluorine environment while staying PubChem-like",
            "probe an interpretable blank-space molecule, not a direct seed analog",
            "combine seed-relevant functional groups in a new connectivity pattern that may form a sparse-region bridge",
        ],
    }
    options = focus_bank.get(depth, focus_bank["local"])
    return options[(int(round_index) + int(batch_index) - 2) % len(options)]


def _rotate_rows(seed_rows: List[Dict[str, Any]], offset: int) -> List[Dict[str, Any]]:
    if not seed_rows:
        return seed_rows
    offset = int(offset) % len(seed_rows)
    if offset == 0:
        return list(seed_rows)
    return list(seed_rows[offset:]) + list(seed_rows[:offset])


def _balance_seed_usage(
    seed_rows: List[Dict[str, Any]],
    usage_counts: Counter[str],
    offset: int,
) -> List[Dict[str, Any]]:
    if not seed_rows:
        return seed_rows
    stride = (int(offset) % 7) + 1
    return sorted(
        seed_rows,
        key=lambda row: (
            int(usage_counts.get(str(row.get("analysis_id", "")), 0)),
            (int(offset) + stride * _stable_row_index(row)) % max(len(seed_rows), 1),
        ),
    )


def _stable_row_index(row: Dict[str, Any]) -> int:
    value = str(row.get("analysis_id") or row.get("smiles_canonical") or "")
    if not value:
        return 0
    return int(sha256(value.encode("utf-8")).hexdigest()[:8], 16)


def _prompt_variation(strategy_key: str, task: BatchTask, prompt_feedback: Optional[Dict[str, Any]]) -> str:
    depth = _strategy_depth_from_key(strategy_key)
    accepted_rate = float((prompt_feedback or {}).get("llm_accept_rate", 1.0))
    low_accept = accepted_rate < 0.08
    bank = {
        "local": [
            "Use less-used seed motifs first; avoid only changing chain length.",
            "Change one connectivity feature and one fluorine environment together.",
            "Prefer positional isomers or ring/open-chain alternatives over close repeats.",
        ],
        "boundary": [
            "Cross seed motifs with a different linker order, not a direct analog repeat.",
            "Try a different heteroatom neighborhood while staying neutral and single-component.",
            "Bridge toward adjacent chemistry using a scaffold not shown verbatim in the seeds.",
        ],
        "frontier": [
            "Explore a plausible low-density scaffold family instead of extending the same tail.",
            "Use compact electrolyte-like motifs with a new topology around the fluorinated group.",
            "Try PubChem-like but less obvious neutral fluorinated motifs near the cluster boundary.",
            "Avoid close seed analogs; make a moderate scaffold or heteroatom-environment change.",
        ],
        "open": [
            "Use seeds as loose context only; choose a distinct PubChem-like fluorinated electrolyte scaffold.",
            "Aim for sparse mapped-space coverage with moderate novelty, not a direct target-cluster hit.",
            "Explore a chemically interpretable blank-space motif while preserving neutral single-component SMILES.",
            "Bridge motifs from the seed neighborhood without copying a seed scaffold.",
        ],
    }
    options = bank.get(depth, bank["local"])
    text = options[(task.round_index + task.batch_index + task.target_cluster) % len(options)]
    if low_accept:
        text += " Recent batches had low accepted output, so make a larger scaffold-level change while preserving valid SMILES and fluorine."
    return text


def _strategy_depth_from_key(strategy_key: str) -> str:
    for depth in ("open", "frontier", "boundary", "local"):
        if str(strategy_key).endswith(f"_{depth}"):
            return depth
    return "local"


def _build_task_feedback(
    prompt_feedback: Optional[Dict[str, Any]],
    task: BatchTask,
    config: GenerationConfig,
    seen_raw_canonical: set[str],
    write_lock: threading.Lock,
) -> Dict[str, Any]:
    task_feedback = dict(prompt_feedback or {})
    if task.diversity_focus:
        task_feedback["diversity_focus"] = task.diversity_focus
    if getattr(config, "llm_prompt_variation", True):
        task_feedback["prompt_variation"] = _prompt_variation(task.strategy_key, task, prompt_feedback)
    if getattr(config, "llm_batch_avoid_recent", 0) and seen_raw_canonical:
        with write_lock:
            seen_snapshot = list(seen_raw_canonical)
        task_feedback["batch_avoid_smiles"] = seen_snapshot[: max(0, int(config.llm_batch_avoid_recent))]
    return task_feedback


def _normalize_source_seed_ids(
    raw_value: Any,
    allowed_seed_ids: set[str],
    fallback_seed_id: str,
) -> List[str]:
    values: List[Any]
    if isinstance(raw_value, str):
        text = raw_value.strip()
        if not text:
            values = []
        elif text.startswith("["):
            try:
                parsed = ast.literal_eval(text)
            except Exception:
                parsed = [text]
            values = list(parsed) if isinstance(parsed, (list, tuple, set)) else [parsed]
        else:
            values = [text]
    elif isinstance(raw_value, (list, tuple, set)):
        values = list(raw_value)
    elif raw_value is None:
        values = []
    else:
        values = [raw_value]

    normalized: List[str] = []
    for value in values:
        candidate = str(value).strip()
        if candidate in allowed_seed_ids and candidate not in normalized:
            normalized.append(candidate)
    if not normalized:
        normalized.append(fallback_seed_id)
    return normalized


def _add_canonical_variant(variants: List[str], smiles: str, original: Optional[str]) -> None:
    RDLogger.DisableLog("rdApp.error")
    try:
        canonical = canonicalize_smiles(smiles)
    finally:
        RDLogger.EnableLog("rdApp.error")
    if canonical and canonical != original and canonical not in variants:
        variants.append(canonical)


def _rdkit_single_atom_template_edits(smiles: str, strategy_key: str) -> List[str]:
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return []

    variants: List[str] = []
    for atom in mol.GetAtoms():
        if atom.GetIsAromatic() or atom.GetSymbol() != "C" or atom.GetTotalNumHs() <= 0:
            continue

        for atomic_num in [6, 9]:
            if atomic_num == 9 and strategy_key == "B":
                continue
            rw_mol = Chem.RWMol(mol)
            new_atom_idx = rw_mol.AddAtom(Chem.Atom(atomic_num))
            rw_mol.AddBond(atom.GetIdx(), new_atom_idx, Chem.BondType.SINGLE)
            edited = rw_mol.GetMol()
            RDLogger.DisableLog("rdApp.error")
            try:
                Chem.SanitizeMol(edited)
            except Exception:
                continue
            finally:
                RDLogger.EnableLog("rdApp.error")
            canonical = Chem.MolToSmiles(edited, canonical=True)
            if canonical not in variants:
                variants.append(canonical)
            if len(variants) >= 16:
                return variants
    return variants


def _template_mutation_candidates(smiles: str, strategy_key: str) -> List[str]:
    variants: List[str] = []
    canonical = canonicalize_smiles(smiles)
    source = canonical or smiles

    replacement_rules = [
        ("OC(F)(F)F", "OCC(F)(F)F"),
        ("C(F)(F)F", "CC(F)(F)F"),
        ("CC(F)(F)F", "CCC(F)(F)F"),
        ("COC(=O)", "CCOC(=O)"),
        ("CCOC(=O)", "CCCOC(=O)"),
        ("C(=O)OC", "C(=O)OCC"),
        ("C(=O)OCC", "C(=O)OCCC"),
        ("OCF", "OCCF"),
        ("OCCF", "OCCCF"),
        ("OC(F)F", "OCC(F)F"),
        ("C(F)F", "CC(F)F"),
        ("C(F)(F)C(F)(F)F", "C(F)(F)CC(F)(F)F"),
        ("N#CCF", "N#CCCF"),
        ("S(=O)(=O)C", "S(=O)(=O)CC"),
    ]

    for pattern, replacement in replacement_rules:
        start = 0
        while True:
            idx = source.find(pattern, start)
            if idx < 0:
                break
            edited = source[:idx] + replacement + source[idx + len(pattern) :]
            _add_canonical_variant(variants, edited, canonical)
            start = idx + 1

    for edited in _rdkit_single_atom_template_edits(source, strategy_key):
        _add_canonical_variant(variants, edited, canonical)

    return variants


def _template_mutate(smiles: str, variant_index: int, strategy_key: str) -> Optional[str]:
    variants = _template_mutation_candidates(smiles, strategy_key)
    if not variants:
        return None
    return variants[variant_index % len(variants)]


def _template_generate_for_strategy(
    strategy_key: str,
    strategy_rule: Dict[str, Any],
    seeds_df: pd.DataFrame,
    target_raw_count: int,
) -> List[Dict[str, Any]]:
    cluster_targets = _allocate_cluster_raw_targets(strategy_rule, seeds_df, target_raw_count)
    records: List[Dict[str, Any]] = []
    seed_canonical_set = set(seeds_df["smiles_canonical"].dropna().astype(str).tolist())
    seen_generated: set[str] = set()

    for target_cluster in strategy_rule["target_clusters"]:
        cluster_target = int(cluster_targets.get(int(target_cluster), 0))
        if cluster_target <= 0:
            continue
        seed_pool = _build_seed_pool(seeds_df, int(target_cluster))
        seed_rows = seed_pool.to_dict(orient="records")
        if not seed_rows:
            continue

        accepted_for_cluster = 0
        max_attempts = max(cluster_target * 20, len(seed_rows) * 4)
        for idx, seed in enumerate(islice(cycle(seed_rows), max_attempts)):
            if accepted_for_cluster >= cluster_target:
                break
            source_smiles = str(seed["smiles_canonical"])
            variants = _template_mutation_candidates(source_smiles, strategy_key)
            if not variants:
                continue
            variant_round = idx // max(1, len(seed_rows))
            new_smiles = variants[variant_round % len(variants)]
            if new_smiles in seed_canonical_set or new_smiles in seen_generated:
                alternative = next(
                    (
                        item
                        for offset in range(len(variants))
                        for item in [variants[(variant_round + offset) % len(variants)]]
                        if item not in seed_canonical_set and item not in seen_generated
                    ),
                    None,
                )
                if not alternative:
                    continue
                new_smiles = alternative
            seen_generated.add(new_smiles)
            accepted_for_cluster += 1
            records.append(
                {
                    "source_seed_ids": [seed["analysis_id"]],
                    "target_strategy": strategy_key,
                    "target_cluster": int(target_cluster),
                    "llm_reported_target_cluster": None,
                    "new_smiles": new_smiles,
                    "design_rationale": f"{strategy_key} template edit from target cluster {int(target_cluster)}",
                    "generator_backend": "template",
                    "seed_smiles": seed["smiles_canonical"],
                    "seed_family": seed.get("electrolyte_family", classify_electrolyte_family(seed["smiles_canonical"])),
                }
            )
    return records


def _llm_generate_for_strategy(
    strategy_key: str,
    strategy_rule: Dict[str, Any],
    seeds_df: pd.DataFrame,
    target_raw_count: int,
    config: GenerationConfig,
    additional_mode: bool = False,
    batch_namespace: str = "",
    prompt_feedback: Optional[Dict[str, Any]] = None,
) -> List[Dict[str, Any]]:
    client = create_chat_client(
        provider=getattr(config, "llm_provider", "siliconflow"),
        base_url=getattr(config, "llm_base_url", "") or None,
        api_key_env=getattr(config, "llm_api_key_env", "") or None,
    )
    cluster_rule_map = {
        int(cluster_rule["target_cluster"]): cluster_rule
        for cluster_rule in strategy_rule["cluster_rules"]
    }
    cluster_targets = _allocate_cluster_raw_targets(strategy_rule, seeds_df, target_raw_count)

    records: List[Dict[str, Any]] = []
    success_batch_ids = _load_success_batch_ids(config)
    raw_records_for_resume = _read_raw_records(config) if additional_mode else _load_existing_raw_records(config)
    existing_by_strategy = [
        row
        for row in raw_records_for_resume
        if row.get("target_strategy") == strategy_key
    ]
    records.extend(existing_by_strategy)
    seen_raw_canonical: set[str] = set()
    seed_canonical: set[str] = set()
    seed_usage = _seed_usage_counts(raw_records_for_resume)
    if getattr(config, "llm_raw_dedup", False):
        seen_raw_canonical, seed_canonical = _get_llm_raw_dedup_sets(config, raw_records_for_resume, seeds_df)
    existing_count_by_cluster = Counter()
    if not additional_mode:
        existing_count_by_cluster = Counter(int(row.get("target_cluster", -1)) for row in existing_by_strategy)
    write_lock = threading.Lock()
    rate_lock = threading.Lock()
    rate_state = {"next_allowed": 0.0}
    progress: Optional[ProgressBar] = None

    def _namespaced_task(task: BatchTask) -> BatchTask:
        if not batch_namespace:
            return task
        return BatchTask(
            batch_id=f"{batch_namespace}_{task.batch_id}",
            strategy_key=task.strategy_key,
            target_cluster=task.target_cluster,
            round_index=task.round_index,
            batch_index=task.batch_index,
            seed_batch=task.seed_batch,
            prompt_target_count=task.prompt_target_count,
            diversity_focus=task.diversity_focus,
        )

    def _run_task(task: BatchTask) -> BatchResult:
        cluster_id = int(task.target_cluster)
        task_feedback = _build_task_feedback(prompt_feedback, task, config, seen_raw_canonical, write_lock)
        prompt = build_generation_prompt(
            strategy_rule=strategy_rule,
            cluster_rule=cluster_rule_map[cluster_id],
            seed_batch=task.seed_batch,
            target_count=task.prompt_target_count,
            feedback=task_feedback,
        )
        prompt_digest = _prompt_hash(prompt)
        logger.info(
            "Submitting LLM batch %s: strategy=%s cluster=%s target_count=%d prompt_chars=%d max_tokens=%d timeout=%.1fs thinking=%s.",
            task.batch_id,
            strategy_key,
            cluster_id,
            task.prompt_target_count,
            len(prompt),
            config.llm_max_tokens,
            float(config.llm_timeout_sec),
            config.llm_enable_thinking,
        )
        try:
            started_at = time.monotonic()
            raw, parsed, attempt = _call_llm_with_retry(
                client,
                prompt,
                task.batch_id,
                config,
                write_lock=write_lock,
                rate_lock=rate_lock,
                rate_state=rate_state,
            )
            return BatchResult(
                task=task,
                prompt_digest=prompt_digest,
                parsed=parsed,
                attempt=attempt,
                elapsed_sec=time.monotonic() - started_at,
                raw_char_count=len(raw),
            )
        except Exception as exc:
            return BatchResult(task=task, prompt_digest=prompt_digest, parsed=[], attempt=0, error=str(exc))

    def _record_batch_result(result: BatchResult, cluster_target: int) -> None:
        nonlocal progress
        task = result.task
        cluster_id = int(task.target_cluster)
        if result.error:
            _append_jsonl_locked(
                {
                    "batch_id": task.batch_id,
                    "strategy": strategy_key,
                    "target_cluster": cluster_id,
                    "round_index": task.round_index,
                    "batch_index": task.batch_index,
                    "model": config.default_model,
                    "prompt_hash": result.prompt_digest,
                    "status": "failed_batch",
                    "error": result.error,
                    "elapsed_sec": round(result.elapsed_sec, 3),
                },
                _failure_log_path(config),
                write_lock,
            )
            logger.warning("LLM batch %s failed: %s", task.batch_id, result.error)
            if progress is not None:
                progress.update(1, suffix=f"last={task.batch_id} failed")
            return

        batch_records: List[Dict[str, Any]] = []
        allowed_seed_ids = {str(row["analysis_id"]) for row in task.seed_batch}
        fallback_seed_id = str(task.seed_batch[0]["analysis_id"])

        for obj in result.parsed:
            if existing_count_by_cluster.get(cluster_id, 0) >= cluster_target:
                break
            new_smiles = str(obj.get("new_smiles", "")).strip()
            if not new_smiles:
                continue
            if getattr(config, "llm_raw_dedup", False):
                canonical_new = _canonicalize_quiet(new_smiles)
                if canonical_new and (canonical_new in seen_raw_canonical or canonical_new in seed_canonical):
                    logger.info(
                        "Skipping duplicate LLM raw candidate before write: batch=%s smiles=%s canonical=%s.",
                        task.batch_id,
                        new_smiles,
                        canonical_new,
                    )
                    continue
                if canonical_new:
                    with write_lock:
                        seen_raw_canonical.add(canonical_new)
            candidate_id = f"{strategy_key}_{len(records) + 1:06d}"
            record = {
                "candidate_id": candidate_id,
                "source_seed_ids": _normalize_source_seed_ids(
                    obj.get("source_seed_ids"),
                    allowed_seed_ids=allowed_seed_ids,
                    fallback_seed_id=fallback_seed_id,
                ),
                "target_strategy": strategy_key,
                "target_cluster": cluster_id,
                "llm_reported_target_cluster": obj.get("target_cluster"),
                "new_smiles": new_smiles,
                "design_rationale": str(obj.get("design_rationale", "")).strip(),
                "generator_backend": "llm",
                "seed_smiles": task.seed_batch[0]["smiles_canonical"],
                "seed_family": task.seed_batch[0].get("electrolyte_family", ""),
                "llm_batch_id": task.batch_id,
                "llm_round_index": task.round_index,
                "llm_batch_index": task.batch_index,
                "llm_attempt": result.attempt,
                "llm_model": config.default_model,
                "prompt_hash": result.prompt_digest,
                "adaptive_prompt_mode": str((prompt_feedback or {}).get("mode") or "balanced"),
            }
            batch_records.append(record)
            records.append(record)
            existing_count_by_cluster[cluster_id] += 1
            append_jsonl(record, _raw_path(config))

        _append_jsonl_locked(
            {
                "batch_id": task.batch_id,
                "strategy": strategy_key,
                "target_cluster": cluster_id,
                "round_index": task.round_index,
                "batch_index": task.batch_index,
                "model": config.default_model,
                "prompt_hash": result.prompt_digest,
                "status": "success",
                "attempt": result.attempt,
                "parsed_count": len(result.parsed),
                "accepted_count": len(batch_records),
                "elapsed_sec": round(result.elapsed_sec, 3),
                "raw_char_count": result.raw_char_count,
            },
            _success_log_path(config),
            write_lock,
        )

        logger.info(
            "Completed LLM batch %s: parsed=%d accepted=%d elapsed=%.1fs response_chars=%d cumulative_cluster=%d cumulative_strategy=%d.",
            task.batch_id,
            len(result.parsed),
            len(batch_records),
            result.elapsed_sec,
            result.raw_char_count,
            existing_count_by_cluster.get(cluster_id, 0),
            len(records),
        )
        if progress is not None:
            progress.update(1, suffix=f"last={task.batch_id} {result.elapsed_sec:.1f}s")

    cluster_work: List[tuple[int, int, List[BatchTask]]] = []
    for target_cluster in strategy_rule["target_clusters"]:
        cluster_id = int(target_cluster)
        cluster_target = int(cluster_targets.get(cluster_id, 0))
        if cluster_target <= 0:
            continue

        seed_pool = _build_seed_pool(seeds_df, cluster_id)
        if seed_pool.empty:
            logger.warning(
                "No seed molecules were found for strategy %s target cluster %s; falling back to full seed set.",
                strategy_key,
                cluster_id,
            )
            seed_pool = seeds_df

        seed_rows = seed_pool.to_dict(orient="records")
        seed_rows = _mix_generated_anchors(seed_rows, prompt_feedback, strategy_key, cluster_id)
        rotation_offset = (_namespace_index(batch_namespace) * max(1, config.prompt_seed_batch_size)) + cluster_id
        if getattr(config, "llm_seed_usage_balancing", True):
            seed_rows = _balance_seed_usage(seed_rows, seed_usage, rotation_offset)
        if getattr(config, "llm_seed_rotation", True):
            seed_rows = _rotate_rows(seed_rows, rotation_offset)
        remaining_for_cluster = max(cluster_target - existing_count_by_cluster.get(cluster_id, 0), 0)
        if remaining_for_cluster <= 0:
            continue

        tasks = [
            _namespaced_task(task)
            for task in _make_batch_tasks(
                strategy_key=strategy_key,
                target_cluster=cluster_id,
                seed_rows=seed_rows,
                target_raw_count=remaining_for_cluster,
                config=config,
            )
        ]
        if not tasks and remaining_for_cluster > 0:
            logger.warning(
                "Strategy %s cluster %s had no batch tasks despite remaining quota %d.",
                strategy_key,
                cluster_id,
                remaining_for_cluster,
            )
            continue

        runnable_tasks = []
        for task in tasks:
            if existing_count_by_cluster.get(cluster_id, 0) >= cluster_target:
                break
            if task.batch_id in success_batch_ids:
                logger.info("Skipping completed LLM batch %s.", task.batch_id)
                continue
            runnable_tasks.append(task)

        if not runnable_tasks:
            continue

        cluster_work.append((cluster_id, cluster_target, runnable_tasks))

    total_batches = sum(len(tasks) for _, _, tasks in cluster_work)
    progress = ProgressBar(f"LLM {strategy_key}", total_batches, mode=getattr(config, "progress", "auto"))

    for cluster_id, cluster_target, runnable_tasks in cluster_work:
        worker_count = max(1, int(getattr(config, "llm_workers", 1)))
        if worker_count == 1:
            for task in runnable_tasks:
                if existing_count_by_cluster.get(cluster_id, 0) >= cluster_target:
                    break
                logger.info(
                    "Starting LLM batch %s for strategy %s target cluster %s (accepted %d/%d in cluster).",
                    task.batch_id,
                    strategy_key,
                    cluster_id,
                    existing_count_by_cluster.get(cluster_id, 0),
                    cluster_target,
                )
                _record_batch_result(_run_task(task), cluster_target)
        else:
            logger.info(
                "Starting %d LLM batches for strategy %s target cluster %s with %d workers.",
                len(runnable_tasks),
                strategy_key,
                cluster_id,
                worker_count,
            )
            with ThreadPoolExecutor(max_workers=worker_count) as executor:
                futures = {executor.submit(_run_task, task): task for task in runnable_tasks}
                for future in as_completed(futures):
                    _record_batch_result(future.result(), cluster_target)

        if existing_count_by_cluster.get(cluster_id, 0) < cluster_target:
            logger.warning(
                "Strategy %s cluster %s produced %d/%d raw LLM records before max rounds were exhausted.",
                strategy_key,
                cluster_id,
                existing_count_by_cluster.get(cluster_id, 0),
                cluster_target,
            )
    if progress is not None:
        progress.close()
    return records


def generate_candidates(
    context: Dict[str, Any],
    rulebook: Dict[str, Any],
    config: GenerationConfig,
    strategy_targets: Optional[Dict[str, int]] = None,
    additional_mode: bool = False,
    batch_namespace: str = "",
    prompt_feedback_by_strategy: Optional[Dict[str, Dict[str, Any]]] = None,
) -> List[Dict[str, Any]]:
    seeds_df = load_seed_dataset_with_smiles_clusters(config)
    if config.generator_backend == "llm" and not config.resume:
        _reset_llm_runtime_outputs(config)
    target_map = strategy_targets or config.strategy_targets
    raw_target_map = {
        strategy: max(int(target * config.oversample_factor), target)
        for strategy, target in target_map.items()
    }

    by_strategy_rule = {
        item["strategy"]: item for item in rulebook["strategies"]
    }
    generated: List[Dict[str, Any]] = []

    for strategy_key in config.strategy_templates:
        target_raw_count = raw_target_map.get(strategy_key, 0)
        if target_raw_count <= 0:
            if config.generator_backend == "llm" and additional_mode:
                generated.extend(
                    row
                    for row in _read_raw_records(config)
                    if row.get("target_strategy") == strategy_key
                )
            continue
        strategy_rule = by_strategy_rule[strategy_key]
        if config.generator_backend == "llm":
            rows = _llm_generate_for_strategy(
                strategy_key,
                strategy_rule,
                seeds_df,
                target_raw_count,
                config,
                additional_mode=additional_mode,
                batch_namespace=batch_namespace,
                prompt_feedback=(prompt_feedback_by_strategy or {}).get(strategy_key),
            )
        else:
            rows = _template_generate_for_strategy(strategy_key, strategy_rule, seeds_df, target_raw_count)
        for idx, row in enumerate(rows, start=1):
            row["candidate_id"] = row.get("candidate_id") or f"{strategy_key}_{idx:06d}"
            generated.append(row)

    if config.generator_backend != "llm":
        write_jsonl(generated, _raw_path(config))
    elif not path_exists(_raw_path(config)):
        write_jsonl(generated, _raw_path(config))
    if config.generator_backend == "llm" and additional_mode:
        generated = _read_raw_records(config)
    logger.info("Generated %d raw candidate proposals.", len(generated))
    return generated
