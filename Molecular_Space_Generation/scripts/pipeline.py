from __future__ import annotations

import argparse
import logging
import re
from pathlib import Path
from typing import Dict, List

from .config import GenerationConfig, ensure_generation_dirs, make_default_config
from .context_builder import build_generation_context
from .filters import filter_candidates
from .generator import generate_candidates
from .io_utils import read_csv, read_jsonl
from .reporting import build_reports
from .rulebook_builder import build_rulebook
from .selector import select_candidates
from .space_mapper import map_candidates_to_space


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
    missing = [path for path in required if not path.exists()]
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
    map_input_df = filtered_df[filtered_df["rule_pass"]].copy()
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
    if stage == "report" or stage == "all":
        build_reports(len(raw_records), filtered_df, mapped_df, selected_df, config)
    return results


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Space-guided molecular generation pipeline.")
    parser.add_argument("--stage", choices=["context", "generate", "select", "report", "all"], default="all")
    parser.add_argument("--space-dir", type=str, default=None)
    parser.add_argument("--seed-csv", type=str, default=None)
    parser.add_argument("--target-unique", type=int, default=20000)
    parser.add_argument("--progress", choices=["auto", "on", "off"], default=None)
    parser.add_argument("--oversample-factor", type=float, default=None)
    parser.add_argument(
        "--adaptive-generation",
        action="store_true",
        default=None,
        help="When LLM selection is short, generate only additional shortage-driven raw candidates.",
    )
    parser.add_argument("--generator-backend", choices=["template", "llm"], default="template")
    parser.add_argument("--selector-backend", choices=["heuristic", "llm4opt"], default="heuristic")
    parser.add_argument("--model", type=str, default=None)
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
    if args.progress is not None:
        config.progress = str(args.progress)
    config.target_unique = int(args.target_unique)
    config.strategy_targets = _scale_strategy_targets(config.target_unique)
    if args.oversample_factor is not None:
        config.oversample_factor = float(args.oversample_factor)
    if args.adaptive_generation is not None:
        config.adaptive_generation = bool(args.adaptive_generation)
    config.generator_backend = args.generator_backend
    config.selector_backend = args.selector_backend
    config.resume = bool(args.resume)
    if args.model:
        config.default_model = args.model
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
    if args.llm_enable_thinking is not None:
        config.llm_enable_thinking = bool(args.llm_enable_thinking)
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
    ensure_generation_dirs(config)
    return config


def run_pipeline(config: GenerationConfig, stage: str) -> Dict[str, object]:
    results: Dict[str, object] = {}
    _preflight_runtime_assets(config, stage)
    context = build_generation_context(config)
    rulebook = build_rulebook(context, config)
    results["context"] = context
    results["rulebook"] = rulebook
    if stage == "context":
        return results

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
        for round_idx in range(1, max(1, config.max_llm_rounds) + 1):
            shortages = {
                strategy: max(quota - int((selected_df["target_strategy"] == strategy).sum()), 0)
                for strategy, quota in config.strategy_targets.items()
            }
            if sum(shortages.values()) == 0:
                break
            logger.info(
                "Selection shortage after round %d: %s. Triggering another LLM generation pass.",
                round_idx,
                shortages,
            )
            previous_raw_count = len(raw_records)
            if config.adaptive_generation:
                refill_idx = refill_start_idx + round_idx - 1
                raw_records = generate_candidates(
                    context,
                    rulebook,
                    config,
                    strategy_targets=shortages,
                    additional_mode=True,
                    batch_namespace=f"refill{refill_idx:03d}",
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
        config.oversample_factor = base_oversample

    if stage == "select":
        return results
    return results


def main(argv: List[str] | None = None) -> None:
    parser = build_arg_parser()
    args = parser.parse_args(argv)
    _configure_logging(args.log_level)
    config = _prepare_config(args)
    run_pipeline(config, args.stage)
