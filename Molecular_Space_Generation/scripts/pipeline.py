from __future__ import annotations

import argparse
import logging
import re
from pathlib import Path
from typing import Dict, List

import pandas as pd

from .config import GenerationConfig, ensure_generation_dirs, make_default_config
from .adaptive_strategy import (
    build_adaptive_round_metrics,
    build_adaptive_strategy_targets,
    build_llm_yield_metrics,
    build_prompt_feedback,
    build_refill_strategy_shortages,
    latest_incremental_metrics,
    write_adaptive_round_metrics,
)
from .context_builder import build_generation_context
from .filters import filter_candidates
from .generator import generate_candidates
from .io_utils import path_exists, read_csv, read_jsonl
from .reporting import build_reports
from .rulebook_builder import build_rulebook
from .selector import select_candidates
from .space_mapper import map_candidates_to_space
from .strategy_modes import configure_cluster_centric_strategies


logger = logging.getLogger(__name__)


def _next_refill_index(config: GenerationConfig) -> int:
    success_path = config.output_dir / "checkpoints" / "llm_success_batches.jsonl"
    max_seen = 0
    for row in read_jsonl(success_path):
        batch_id = str(row.get("batch_id", ""))
        match = re.match(r"refill(\d+)_", batch_id)
        if match:
            max_seen = max(max_seen, int(match.group(1)))
    return max_seen + 1


def _preflight_runtime_assets(config: GenerationConfig, stage: str) -> None:
    if not getattr(config, "preflight_model_assets", True):
        return
    if stage not in {"all", "select", "report"}:
        return
    smiles_transformer_dir = config.space_dir.parents[2] / "models" / "smiles_transformer"
    required = [
        smiles_transformer_dir / "trfm_12_23000.pkl",
        smiles_transformer_dir / "vocab.pkl",
        smiles_transformer_dir / "build_vocab.py",
        smiles_transformer_dir / "pretrain_trfm.py",
    ]
    missing = [path for path in required if not path_exists(path)]
    if missing:
        missing_text = "\n".join(f"- {path}" for path in missing)
        raise RuntimeError(
            "SMILES Transformer remapping assets are missing. Download them before running "
            "`--stage all`, `--stage select`, or `--stage report`:\n"
            "python Molecular_Space_Definition/scripts/analysis/download_model_assets.py --assets smiles_transformer\n"
            f"Missing files:\n{missing_text}"
        )


def _scale_strategy_targets(total: int) -> Dict[str, int]:
    if total <= 0:
        return {"A": 0, "B": 0, "C": 0}
    if total == 20000:
        return {"A": 12000, "B": 6000, "C": 2000}
    counts = {
        "A": int(round(total * 0.60)),
        "B": int(round(total * 0.30)),
    }
    counts["C"] = max(total - counts["A"] - counts["B"], 0)
    diff = total - sum(counts.values())
    counts["A"] += diff
    return counts


def _run_selection_and_reports(
    raw_records: List[Dict[str, object]],
    config: GenerationConfig,
    stage: str,
) -> Dict[str, object]:
    seed_df = read_csv(config.seed_csv)
    filtered_df = filter_candidates(raw_records, seed_df, config)
    if "rule_pass" not in filtered_df.columns:
        filtered_df["rule_pass"] = pd.Series(dtype=bool)
    map_input_df = filtered_df[filtered_df["rule_pass"].fillna(False).astype(bool)].copy()
    mapped_df = map_candidates_to_space(map_input_df, config)
    selected_df = select_candidates(mapped_df, config)
    results: Dict[str, object] = {
        "filtered_count": len(filtered_df),
        "mapped_count": len(mapped_df),
        "selected_count": len(selected_df),
        "filtered_df": filtered_df,
        "mapped_df": mapped_df,
        "selected_df": selected_df,
    }
    if stage in {"select", "report", "all"}:
        build_reports(len(raw_records), filtered_df, mapped_df, selected_df, config)
    return results


def _pending_pubchem_count(filtered_df: pd.DataFrame) -> int:
    if filtered_df.empty or "pubchem_status" not in filtered_df.columns:
        return 0
    return int((filtered_df["pubchem_status"].fillna("").astype(str) == "pending").sum())


def _load_raw_records_for_selection(config: GenerationConfig) -> List[Dict[str, object]]:
    raw_path = config.output_dir / "raw" / "candidates_raw.jsonl"
    raw_records = read_jsonl(raw_path)
    if not raw_records:
        raise RuntimeError(
            f"No raw candidate records found at {raw_path}. "
            "Run `--stage generate` or `--stage all` before `--stage select/report`."
        )
    return raw_records


def _round_new_found_stats(
    previous_raw_count: int,
    previous_found_count: int,
    raw_records: List[Dict[str, object]],
    filtered_df,
) -> Dict[str, object]:
    raw_count = len(raw_records)
    new_raw_count = max(raw_count - int(previous_raw_count), 0)
    found_count = 0
    if "pubchem_status" in filtered_df.columns:
        found_count = int((filtered_df["pubchem_status"] == "found").sum())
    else:
        found_count = int(filtered_df["rule_pass"].sum()) if "rule_pass" in filtered_df.columns else 0
    new_found_count = max(found_count - int(previous_found_count), 0)
    new_found_rate = float(new_found_count) / float(new_raw_count) if new_raw_count > 0 else 0.0
    return {
        "raw_count": raw_count,
        "found_count": found_count,
        "new_raw_count": new_raw_count,
        "new_found_count": new_found_count,
        "new_found_rate": new_found_rate,
    }


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Space-guided molecular generation pipeline.")
    parser.add_argument("--stage", choices=["context", "generate", "select", "report", "all"], default="all")
    parser.add_argument("--space-dir", type=str, default=None)
    parser.add_argument("--seed-csv", type=str, default=None)
    parser.add_argument(
        "--output-dir",
        type=str,
        default=None,
        help="Generation output directory. Use a separate directory for each staged expansion run.",
    )
    parser.add_argument("--target-unique", type=int, default=20000)
    parser.add_argument("--progress", choices=["auto", "on", "off"], default=None)
    parser.add_argument("--oversample-factor", type=float, default=None)
    parser.add_argument("--adaptive-exploration-fraction", type=float, default=None)
    parser.add_argument(
        "--adaptive-generation",
        action="store_true",
        default=None,
        help="When LLM selection is short, generate only additional shortage-driven raw candidates.",
    )
    parser.add_argument("--generator-backend", choices=["template", "llm"], default="template")
    parser.add_argument("--selector-backend", choices=["heuristic", "llm4opt"], default="heuristic")
    parser.add_argument("--strategy-mode", choices=["legacy_abc", "cluster"], default=None)
    parser.add_argument("--model", type=str, default=None)
    parser.add_argument(
        "--llm-provider",
        choices=["siliconflow", "tencent", "scnet", "openai_compatible"],
        default=None,
        help="OpenAI-compatible LLM provider. Defaults to siliconflow for backward compatibility.",
    )
    parser.add_argument("--llm-base-url", type=str, default=None)
    parser.add_argument("--llm-api-key-env", type=str, default=None)
    parser.add_argument("--resume", dest="resume", action="store_true", default=True)
    parser.add_argument("--no-resume", dest="resume", action="store_false")
    parser.add_argument("--max-llm-rounds", type=int, default=None)
    parser.add_argument("--llm-max-tokens", type=int, default=None)
    parser.add_argument("--llm-timeout-sec", type=float, default=None)
    parser.add_argument("--llm-max-retries", type=int, default=None)
    parser.add_argument("--llm-rate-limit-sec", type=float, default=None)
    parser.add_argument("--llm-workers", type=int, default=None)
    parser.add_argument("--llm-retry-base-sec", type=float, default=None)
    parser.add_argument("--max-candidates-per-prompt", type=int, default=None)
    parser.add_argument("--prompt-seed-batch-size", type=int, default=None)
    parser.add_argument("--llm-enable-thinking", action="store_true", default=None)
    parser.add_argument(
        "--early-stop-poor-rounds",
        action="store_true",
        default=None,
        help="Stop adaptive LLM refill after consecutive low-yield rounds. Existing generated results are kept.",
    )
    parser.add_argument("--early-stop-min-found-rate", type=float, default=None)
    parser.add_argument("--early-stop-min-new-found", type=int, default=None)
    parser.add_argument("--early-stop-patience", type=int, default=None)
    parser.add_argument("--llm-raw-dedup", dest="llm_raw_dedup", action="store_true", default=None)
    parser.add_argument("--no-llm-raw-dedup", dest="llm_raw_dedup", action="store_false")
    parser.add_argument("--llm-yield-window-refills", type=int, default=None)
    parser.add_argument("--llm-min-strategy-accept-rate", type=float, default=None)
    parser.add_argument("--llm-low-yield-cap", type=int, default=None)
    parser.add_argument("--llm-seed-rotation", dest="llm_seed_rotation", action="store_true", default=None)
    parser.add_argument("--no-llm-seed-rotation", dest="llm_seed_rotation", action="store_false")
    parser.add_argument("--llm-seed-usage-balancing", dest="llm_seed_usage_balancing", action="store_true", default=None)
    parser.add_argument("--no-llm-seed-usage-balancing", dest="llm_seed_usage_balancing", action="store_false")
    parser.add_argument("--llm-prompt-variation", dest="llm_prompt_variation", action="store_true", default=None)
    parser.add_argument("--no-llm-prompt-variation", dest="llm_prompt_variation", action="store_false")
    parser.add_argument("--llm-diversity-focus", dest="llm_diversity_focus", action="store_true", default=None)
    parser.add_argument("--no-llm-diversity-focus", dest="llm_diversity_focus", action="store_false")
    parser.add_argument("--llm-batch-avoid-recent", type=int, default=None)
    parser.add_argument("--adaptive-budget-mode", choices=["balanced", "economical"], default=None)
    parser.add_argument("--adaptive-quota-mode", choices=["strategy", "cluster", "dynamic"], default=None)
    parser.add_argument(
        "--refill-budget-mode",
        choices=["remaining", "stage_target", "fixed"],
        default=None,
        help=(
            "Budget basis for dynamic adaptive refill rounds. remaining preserves the old tail behavior; "
            "stage_target keeps each refill roughly stage-sized; fixed uses --refill-min-budget."
        ),
    )
    parser.add_argument("--refill-min-budget", type=int, default=None)
    parser.add_argument("--refill-budget-multiplier", type=float, default=None)
    parser.add_argument("--dynamic-probe-per-strategy", type=int, default=None)
    parser.add_argument("--dynamic-pause-patience", type=int, default=None)
    parser.add_argument("--dynamic-pause-min-raw", type=int, default=None)
    parser.add_argument("--dynamic-max-cluster-fraction", type=float, default=None)
    parser.add_argument("--dynamic-productive-budget-fraction", type=float, default=None)
    parser.add_argument("--dynamic-productive-cluster-slack", type=float, default=None)
    parser.add_argument("--dynamic-depth-throttle", dest="dynamic_depth_throttle", action="store_true", default=None)
    parser.add_argument("--no-dynamic-depth-throttle", dest="dynamic_depth_throttle", action="store_false")
    parser.add_argument("--dynamic-local-throttle-min-multiplier", type=float, default=None)
    parser.add_argument("--dynamic-local-throttle-yield-threshold", type=float, default=None)
    parser.add_argument("--dynamic-local-throttle-collapse-threshold", type=float, default=None)
    parser.add_argument("--dynamic-open-growth-multiplier", type=float, default=None)
    parser.add_argument("--max-active-strategies-per-refill", type=int, default=None)
    parser.add_argument("--coverage-reserve-fraction", type=float, default=None)
    parser.add_argument("--exploration-reserve-fraction", type=float, default=None)
    parser.add_argument("--strategy-pause-min-accept-rate", type=float, default=None)
    parser.add_argument("--strategy-pause-patience", type=int, default=None)
    parser.add_argument(
        "--smiles-transformer-device",
        choices=["auto", "cpu", "cuda"],
        default=None,
        help="Device for candidate SMILES Transformer remapping. Defaults to auto.",
    )
    parser.add_argument(
        "--smiles-transformer-batch-size",
        type=int,
        default=None,
        help="Batch size for candidate SMILES Transformer remapping. Defaults to auto.",
    )
    parser.add_argument(
        "--pubchem-validation",
        choices=["auto", "on", "off"],
        default=None,
        help="PubChem CID pre-validation. auto enables it for llm backend and disables it for template backend.",
    )
    parser.add_argument("--pubchem-timeout-sec", type=float, default=None)
    parser.add_argument("--pubchem-max-retries", type=int, default=None)
    parser.add_argument("--pubchem-rate-limit-sec", type=float, default=None)
    parser.add_argument("--pubchem-workers", type=int, default=None)
    parser.add_argument("--pubchem-stage-recovery-attempts", type=int, default=None)
    parser.add_argument("--pubchem-circuit-breaker-errors", type=int, default=None)
    parser.add_argument("--pubchem-circuit-breaker-cooldown-sec", type=float, default=None)
    parser.add_argument(
        "--filter-mode",
        choices=["incremental", "full"],
        default=None,
        help="Filter only new raw records when safe, or force a full raw rescan.",
    )
    parser.add_argument(
        "--filter-retry-pending",
        dest="filter_retry_pending",
        action="store_true",
        default=None,
        help="In incremental mode, re-query rows that previously had pubchem_status=pending.",
    )
    parser.add_argument(
        "--no-filter-retry-pending",
        dest="filter_retry_pending",
        action="store_false",
        help="In incremental mode, keep previous PubChem-pending rows and scan only new raw records.",
    )
    parser.add_argument("--filter-checkpoint-interval", type=int, default=None)
    parser.add_argument("--log-level", default="INFO")
    return parser


def _configure_logging(level: str) -> None:
    numeric = getattr(logging, level.upper(), logging.INFO)
    logging.basicConfig(level=numeric, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")


def _prepare_config(args: argparse.Namespace) -> GenerationConfig:
    config = make_default_config()
    if args.space_dir:
        config.space_dir = Path(args.space_dir).resolve()
    if args.seed_csv:
        config.seed_csv = Path(args.seed_csv).resolve()
    if args.output_dir:
        config.output_dir = Path(args.output_dir).resolve()
    if args.progress is not None:
        config.progress = str(args.progress)
    config.target_unique = int(args.target_unique)
    if args.strategy_mode is not None:
        config.strategy_mode = str(args.strategy_mode)
    if config.strategy_mode == "cluster":
        configure_cluster_centric_strategies(config)
    else:
        config.strategy_targets = _scale_strategy_targets(config.target_unique)
    if args.oversample_factor is not None:
        config.oversample_factor = float(args.oversample_factor)
    if args.adaptive_exploration_fraction is not None:
        config.adaptive_exploration_fraction = float(args.adaptive_exploration_fraction)
    if args.adaptive_generation is not None:
        config.adaptive_generation = bool(args.adaptive_generation)
    config.generator_backend = args.generator_backend
    config.selector_backend = args.selector_backend
    config.resume = bool(args.resume)
    if args.model:
        config.default_model = args.model
    if args.llm_provider is not None:
        config.llm_provider = str(args.llm_provider)
    if args.llm_base_url is not None:
        config.llm_base_url = str(args.llm_base_url)
    if args.llm_api_key_env is not None:
        config.llm_api_key_env = str(args.llm_api_key_env)
    if args.max_llm_rounds is not None:
        config.max_llm_rounds = int(args.max_llm_rounds)
    if args.llm_max_tokens is not None:
        config.llm_max_tokens = int(args.llm_max_tokens)
    if args.llm_timeout_sec is not None:
        config.llm_timeout_sec = float(args.llm_timeout_sec)
    if args.llm_max_retries is not None:
        config.llm_max_retries = int(args.llm_max_retries)
    if args.llm_rate_limit_sec is not None:
        config.llm_rate_limit_sec = float(args.llm_rate_limit_sec)
    if args.llm_workers is not None:
        config.llm_workers = max(1, int(args.llm_workers))
    if args.llm_retry_base_sec is not None:
        config.llm_retry_base_sec = float(args.llm_retry_base_sec)
    if args.max_candidates_per_prompt is not None:
        config.max_candidates_per_prompt = max(1, int(args.max_candidates_per_prompt))
    if args.prompt_seed_batch_size is not None:
        config.prompt_seed_batch_size = max(1, int(args.prompt_seed_batch_size))
    _apply_llm_efficiency_overrides(config, args)
    if args.smiles_transformer_device is not None:
        config.smiles_transformer_device = str(args.smiles_transformer_device)
    if args.smiles_transformer_batch_size is not None:
        config.smiles_transformer_batch_size = int(args.smiles_transformer_batch_size)
    if args.pubchem_validation is not None:
        config.pubchem_validation = str(args.pubchem_validation)
    if args.pubchem_timeout_sec is not None:
        config.pubchem_timeout_sec = float(args.pubchem_timeout_sec)
    if args.pubchem_max_retries is not None:
        config.pubchem_max_retries = int(args.pubchem_max_retries)
    if args.pubchem_rate_limit_sec is not None:
        config.pubchem_rate_limit_sec = float(args.pubchem_rate_limit_sec)
    if args.pubchem_workers is not None:
        config.pubchem_workers = max(1, int(args.pubchem_workers))
    if args.pubchem_stage_recovery_attempts is not None:
        config.pubchem_stage_recovery_attempts = max(0, int(args.pubchem_stage_recovery_attempts))
    if args.pubchem_circuit_breaker_errors is not None:
        config.pubchem_circuit_breaker_errors = max(0, int(args.pubchem_circuit_breaker_errors))
    if args.pubchem_circuit_breaker_cooldown_sec is not None:
        config.pubchem_circuit_breaker_cooldown_sec = max(
            0.0,
            float(args.pubchem_circuit_breaker_cooldown_sec),
        )
    if args.filter_mode is not None:
        config.filter_mode = str(args.filter_mode)
    if args.filter_retry_pending is not None:
        config.filter_retry_pending = bool(args.filter_retry_pending)
    if args.filter_checkpoint_interval is not None:
        config.filter_checkpoint_interval = max(0, int(args.filter_checkpoint_interval))
    ensure_generation_dirs(config)
    return config


def _apply_llm_efficiency_overrides(config: GenerationConfig, args: argparse.Namespace) -> None:
    if args.llm_enable_thinking is not None:
        config.llm_enable_thinking = bool(args.llm_enable_thinking)
    if args.early_stop_poor_rounds is not None:
        config.early_stop_poor_rounds = bool(args.early_stop_poor_rounds)
    if args.early_stop_min_found_rate is not None:
        config.early_stop_min_found_rate = max(0.0, float(args.early_stop_min_found_rate))
    if args.early_stop_min_new_found is not None:
        config.early_stop_min_new_found = max(0, int(args.early_stop_min_new_found))
    if args.early_stop_patience is not None:
        config.early_stop_patience = max(1, int(args.early_stop_patience))
    if args.llm_raw_dedup is not None:
        config.llm_raw_dedup = bool(args.llm_raw_dedup)
    if args.llm_yield_window_refills is not None:
        config.llm_yield_window_refills = max(1, int(args.llm_yield_window_refills))
    if args.llm_min_strategy_accept_rate is not None:
        config.llm_min_strategy_accept_rate = max(0.0, float(args.llm_min_strategy_accept_rate))
    if args.llm_low_yield_cap is not None:
        config.llm_low_yield_cap = max(0, int(args.llm_low_yield_cap))
    if args.llm_seed_rotation is not None:
        config.llm_seed_rotation = bool(args.llm_seed_rotation)
    if args.llm_seed_usage_balancing is not None:
        config.llm_seed_usage_balancing = bool(args.llm_seed_usage_balancing)
    if args.llm_prompt_variation is not None:
        config.llm_prompt_variation = bool(args.llm_prompt_variation)
    if args.llm_diversity_focus is not None:
        config.llm_diversity_focus = bool(args.llm_diversity_focus)
    if args.llm_batch_avoid_recent is not None:
        config.llm_batch_avoid_recent = max(0, int(args.llm_batch_avoid_recent))
    if args.adaptive_budget_mode is not None:
        config.adaptive_budget_mode = str(args.adaptive_budget_mode)
    if args.adaptive_quota_mode is not None:
        config.adaptive_quota_mode = str(args.adaptive_quota_mode)
    if args.refill_budget_mode is not None:
        config.refill_budget_mode = str(args.refill_budget_mode)
    if args.refill_min_budget is not None:
        config.refill_min_budget = max(0, int(args.refill_min_budget))
    if args.refill_budget_multiplier is not None:
        config.refill_budget_multiplier = max(0.0, float(args.refill_budget_multiplier))
    if args.dynamic_probe_per_strategy is not None:
        config.dynamic_probe_per_strategy = max(0, int(args.dynamic_probe_per_strategy))
    if args.dynamic_pause_patience is not None:
        config.dynamic_pause_patience = max(1, int(args.dynamic_pause_patience))
    if args.dynamic_pause_min_raw is not None:
        config.dynamic_pause_min_raw = max(1, int(args.dynamic_pause_min_raw))
    if args.dynamic_max_cluster_fraction is not None:
        config.dynamic_max_cluster_fraction = max(0.05, min(float(args.dynamic_max_cluster_fraction), 1.0))
    if args.dynamic_productive_budget_fraction is not None:
        config.dynamic_productive_budget_fraction = max(0.10, min(float(args.dynamic_productive_budget_fraction), 0.95))
    if args.dynamic_productive_cluster_slack is not None:
        config.dynamic_productive_cluster_slack = max(0.0, min(float(args.dynamic_productive_cluster_slack), 1.0))
    if args.dynamic_depth_throttle is not None:
        config.dynamic_depth_throttle = bool(args.dynamic_depth_throttle)
    if args.dynamic_local_throttle_min_multiplier is not None:
        config.dynamic_local_throttle_min_multiplier = max(
            0.05,
            min(float(args.dynamic_local_throttle_min_multiplier), 1.0),
        )
    if args.dynamic_local_throttle_yield_threshold is not None:
        config.dynamic_local_throttle_yield_threshold = max(0.0, float(args.dynamic_local_throttle_yield_threshold))
    if args.dynamic_local_throttle_collapse_threshold is not None:
        config.dynamic_local_throttle_collapse_threshold = max(
            0.0,
            min(float(args.dynamic_local_throttle_collapse_threshold), 1.0),
        )
    if args.dynamic_open_growth_multiplier is not None:
        config.dynamic_open_growth_multiplier = max(0.5, min(float(args.dynamic_open_growth_multiplier), 2.0))
    if args.max_active_strategies_per_refill is not None:
        config.max_active_strategies_per_refill = max(0, int(args.max_active_strategies_per_refill))
    if args.coverage_reserve_fraction is not None:
        config.coverage_reserve_fraction = max(0.0, min(float(args.coverage_reserve_fraction), 0.5))
    if args.exploration_reserve_fraction is not None:
        config.exploration_reserve_fraction = max(0.0, min(float(args.exploration_reserve_fraction), 0.4))
    if args.strategy_pause_min_accept_rate is not None:
        config.strategy_pause_min_accept_rate = max(0.0, float(args.strategy_pause_min_accept_rate))
    if args.strategy_pause_patience is not None:
        config.strategy_pause_patience = max(1, int(args.strategy_pause_patience))


def run_pipeline(config: GenerationConfig, stage: str) -> Dict[str, object]:
    results: Dict[str, object] = {}
    _preflight_runtime_assets(config, stage)
    context = build_generation_context(config)
    rulebook = build_rulebook(context, config)
    results["context"] = context
    results["rulebook"] = rulebook
    if stage == "context":
        return results

    if stage in {"select", "report"}:
        raw_records = _load_raw_records_for_selection(config)
    else:
        raw_records = generate_candidates(context, rulebook, config)
    results["raw_count"] = len(raw_records)
    if stage == "generate":
        return results

    selection_results = _run_selection_and_reports(raw_records, config, stage)
    filtered_df = selection_results["filtered_df"]
    mapped_df = selection_results["mapped_df"]
    selected_df = selection_results["selected_df"]
    results["filtered_count"] = selection_results["filtered_count"]
    results["mapped_count"] = selection_results["mapped_count"]
    results["selected_count"] = selection_results["selected_count"]
    logger.info(
        "Pipeline stage %s summary: raw=%d filtered=%d mapped=%d selected=%d. Reports are under %s.",
        stage,
        int(results["raw_count"]),
        int(results["filtered_count"]),
        int(results["mapped_count"]),
        int(results["selected_count"]),
        config.output_dir / "reports",
    )

    if stage == "all" and config.generator_backend == "llm":
        base_oversample = config.oversample_factor
        refill_start_idx = _next_refill_index(config)
        poor_round_count = 0
        early_stop_reason = ""
        metrics_history = [
            build_adaptive_round_metrics(0, raw_records, filtered_df, selected_df, config)
        ]
        write_adaptive_round_metrics(metrics_history, config)
        for round_idx in range(1, max(1, config.max_llm_rounds) + 1):
            if getattr(config, "strategy_mode", "legacy_abc") == "cluster" and len(selected_df) >= int(config.target_unique):
                break
            llm_yield_metrics = build_llm_yield_metrics(config)
            shortages = build_refill_strategy_shortages(
                selected_df,
                config,
                metrics_history=metrics_history,
                llm_yield_metrics=llm_yield_metrics,
            )
            if sum(shortages.values()) == 0:
                break
            logger.info(
                "Selection shortage after round %d: %s. Triggering another LLM generation pass.",
                round_idx,
                shortages,
            )
            previous_raw_count = len(raw_records)
            previous_found_count = (
                int((filtered_df["pubchem_status"] == "found").sum())
                if "pubchem_status" in filtered_df.columns
                else int(filtered_df["rule_pass"].sum())
            )
            if config.adaptive_generation:
                refill_idx = refill_start_idx + round_idx - 1
                latest_metrics = latest_incremental_metrics(metrics_history)
                if str(getattr(config, "adaptive_quota_mode", "strategy")) == "dynamic":
                    adaptive_targets = shortages
                else:
                    adaptive_targets = build_adaptive_strategy_targets(shortages, latest_metrics, config, llm_yield_metrics)
                prompt_feedback_by_strategy = {
                    strategy: build_prompt_feedback(strategy, latest_metrics, filtered_df, selected_df)
                    for strategy in config.strategy_templates
                }
                logger.info(
                    "Adaptive refill round %d targets=%s prompt_modes=%s low_llm_yield=%s.",
                    round_idx,
                    adaptive_targets,
                    {
                        strategy: feedback.get("mode")
                        for strategy, feedback in prompt_feedback_by_strategy.items()
                    },
                    {
                        strategy: metrics
                        for strategy, metrics in llm_yield_metrics.items()
                        if float(metrics.get("accept_rate", 1.0)) < float(config.llm_min_strategy_accept_rate)
                    },
                )
                raw_records = generate_candidates(
                    context,
                    rulebook,
                    config,
                    strategy_targets=adaptive_targets,
                    additional_mode=True,
                    batch_namespace=f"refill{refill_idx:03d}",
                    prompt_feedback_by_strategy=prompt_feedback_by_strategy,
                )
            else:
                config.oversample_factor = base_oversample + round_idx
                raw_records = generate_candidates(context, rulebook, config)
            results["raw_count"] = len(raw_records)
            if len(raw_records) <= previous_raw_count:
                logger.warning(
                    "No additional raw records were generated after shortage round %d; stopping refinement loop.",
                    round_idx,
                )
                break
            selection_results = _run_selection_and_reports(raw_records, config, stage)
            filtered_df = selection_results["filtered_df"]
            mapped_df = selection_results["mapped_df"]
            selected_df = selection_results["selected_df"]
            results["filtered_count"] = selection_results["filtered_count"]
            results["mapped_count"] = selection_results["mapped_count"]
            results["selected_count"] = selection_results["selected_count"]
            metrics_history.append(
                build_adaptive_round_metrics(round_idx, raw_records, filtered_df, selected_df, config)
            )
            write_adaptive_round_metrics(metrics_history, config)
            round_stats = _round_new_found_stats(
                previous_raw_count,
                previous_found_count,
                raw_records,
                filtered_df,
            )
            logger.info(
                "Round %d incremental yield: new_raw=%d new_found=%d new_found_rate=%.4f selected=%d/%d.",
                round_idx,
                int(round_stats["new_raw_count"]),
                int(round_stats["new_found_count"]),
                float(round_stats["new_found_rate"]),
                len(selected_df),
                int(config.target_unique),
            )
            if config.early_stop_poor_rounds:
                is_poor_round = (
                    int(round_stats["new_raw_count"]) > 0
                    and float(round_stats["new_found_rate"]) < float(config.early_stop_min_found_rate)
                    and int(round_stats["new_found_count"]) < int(config.early_stop_min_new_found)
                )
                poor_round_count = poor_round_count + 1 if is_poor_round else 0
                if poor_round_count >= int(config.early_stop_patience):
                    early_stop_reason = (
                        "poor_round_yield: "
                        f"{poor_round_count} consecutive rounds below "
                        f"min_found_rate={config.early_stop_min_found_rate} and "
                        f"min_new_found={config.early_stop_min_new_found}"
                    )
                    logger.warning("Stopping LLM refill early due to %s.", early_stop_reason)
                    setattr(config, "early_stop_reason", early_stop_reason)
                    build_reports(len(raw_records), filtered_df, mapped_df, selected_df, config)
                    break
        config.oversample_factor = base_oversample

    if stage == "all" and config.pubchem_validation != "off":
        attempts = max(0, int(getattr(config, "pubchem_stage_recovery_attempts", 0)))
        original_retry_pending = bool(getattr(config, "filter_retry_pending", False))
        for attempt_idx in range(1, attempts + 1):
            pending_count = _pending_pubchem_count(filtered_df)
            if pending_count <= 0:
                break
            logger.info(
                "PubChem stage recovery attempt %d/%d will retry %d pending rows without LLM generation.",
                attempt_idx,
                attempts,
                pending_count,
            )
            config.filter_retry_pending = True
            selection_results = _run_selection_and_reports(raw_records, config, stage)
            filtered_df = selection_results["filtered_df"]
            mapped_df = selection_results["mapped_df"]
            selected_df = selection_results["selected_df"]
            results["filtered_count"] = selection_results["filtered_count"]
            results["mapped_count"] = selection_results["mapped_count"]
            results["selected_count"] = selection_results["selected_count"]
            results["filtered_df"] = filtered_df
            results["mapped_df"] = mapped_df
            results["selected_df"] = selected_df
        config.filter_retry_pending = original_retry_pending
        if attempts > 0:
            build_reports(len(raw_records), filtered_df, mapped_df, selected_df, config)

    if stage == "select":
        return results
    return results


def main(argv: List[str] | None = None) -> None:
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    _configure_logging(args.log_level)
    config = _prepare_config(args)
    run_pipeline(config, args.stage)
