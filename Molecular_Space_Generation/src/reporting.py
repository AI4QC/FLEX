from __future__ import annotations

import pandas as pd

from .config import DEFAULT_LLM_PROVIDER, GenerationConfig
from .io_utils import write_csv, write_json, write_markdown


def _format_top_counts(series: pd.Series, top_n: int = 8) -> list[str]:
    if series.empty:
        return ["- None"]
    return [f"- {label}: {int(count)}" for label, count in series.head(top_n).items()]


def build_reports(
    raw_count: int,
    filtered_df: pd.DataFrame,
    mapped_df: pd.DataFrame,
    selected_df: pd.DataFrame,
    config: GenerationConfig,
) -> None:
    shortages = {
        strategy: max(int(quota) - int((selected_df["target_strategy"] == strategy).sum()), 0)
        for strategy, quota in config.strategy_targets.items()
    }
    pubchem_counts = {}
    if "pubchem_status" in filtered_df.columns:
        pubchem_counts = {
            str(status): int(count)
            for status, count in filtered_df["pubchem_status"].fillna("missing").value_counts().sort_index().items()
        }
    if selected_df.empty:
        coverage = pd.DataFrame(
            columns=["target_strategy", "target_cluster", "smiles_transformer_cluster", "count", "strict_hits", "mean_soft_coverage"]
        )
    else:
        coverage = (
            selected_df.groupby(["target_strategy", "target_cluster", "smiles_transformer_cluster"])
            .agg(
                count=("candidate_id", "size"),
                strict_hits=("coverage_strict", "sum"),
                mean_soft_coverage=("coverage_score", "mean"),
            )
            .reset_index()
            .sort_values(["target_strategy", "target_cluster", "count"], ascending=[True, True, False])
        )
    write_csv(coverage, config.output_dir / "reports" / "space_coverage_summary.csv")
    open_summary, open_examples = _build_frontier_open_reports(selected_df)
    write_csv(open_summary, config.output_dir / "reports" / "frontier_open_space_summary.csv")
    write_csv(open_examples, config.output_dir / "reports" / "frontier_open_cluster_examples.csv")

    lines = ["# Selection Summary", ""]
    lines.append(f"- Raw proposals: {raw_count}")
    lines.append(f"- Filtered rows: {len(filtered_df)}")
    rule_pass_count = int(filtered_df["rule_pass"].sum()) if "rule_pass" in filtered_df.columns else 0
    lines.append(f"- Rule-passing rows: {rule_pass_count}")
    lines.append(f"- Mapped rows: {len(mapped_df)}")
    lines.append(f"- Final selected rows: {len(selected_df)}")
    lines.append(f"- Final shortages: {shortages}")
    lines.append("")
    lines.append("## Strategy Counts")
    for strategy, count in selected_df["target_strategy"].value_counts().sort_index().items():
        lines.append(f"- {strategy}: {int(count)}")
    lines.append("")
    lines.append("## Coverage By Strategy")
    if selected_df.empty:
        lines.append("- No selected candidates.")
    else:
        summary = (
            selected_df.groupby("target_strategy")
            .agg(
                strict_hits=("coverage_strict", "sum"),
                mean_soft_coverage=("coverage_score", "mean"),
                mean_rank=("target_cluster_rank_in_smiles_space", "mean"),
            )
            .reset_index()
        )
        for row in summary.to_dict(orient="records"):
            lines.append(
                "- "
                f"{row['target_strategy']}: strict_hits={int(row['strict_hits'])}, "
                f"mean_soft_coverage={float(row['mean_soft_coverage']):.3f}, "
                f"mean_target_rank={float(row['mean_rank']):.3f}"
            )
    lines.append("")
    lines.append("## Target vs Mapped Matrix")
    if selected_df.empty:
        lines.append("- No selected candidates.")
    else:
        matrix = (
            selected_df.groupby(["target_strategy", "target_cluster", "smiles_transformer_cluster"])
            .size()
            .reset_index(name="count")
            .sort_values(["target_strategy", "target_cluster", "count"], ascending=[True, True, False])
        )
        for row in matrix.to_dict(orient="records"):
            lines.append(
                "- "
                f"{row['target_strategy']} target={row['target_cluster']} mapped={row['smiles_transformer_cluster']} "
                f"count={int(row['count'])}"
            )
    lines.append("")
    lines.append("## Frontier/Open Exploration")
    if open_summary.empty:
        lines.append("- No selected frontier/open candidates.")
    else:
        for row in open_summary.to_dict(orient="records"):
            lines.append(
                "- "
                f"{row['generation_depth']} strategy={row['target_strategy']} "
                f"target={row['target_cluster']} mapped={row['smiles_transformer_cluster']} "
                f"count={int(row['count'])} mean_rank={float(row['mean_target_rank']):.2f} "
                f"mean_nearest_seed_similarity={float(row['mean_nearest_seed_similarity']):.3f}"
            )
    lines.append("")
    lines.append("## PubChem Validation")
    if not pubchem_counts:
        lines.append("- No PubChem status recorded.")
    else:
        for status, count in sorted(pubchem_counts.items()):
            lines.append(f"- {status}: {count}")
    lines.append("")
    lines.append("## Failure Reasons")
    if {"rule_pass", "rule_fail_reason"}.issubset(filtered_df.columns):
        fail_counts = (
            filtered_df.loc[~filtered_df["rule_pass"].fillna(False).astype(bool), "rule_fail_reason"]
            .value_counts()
            .sort_values(ascending=False)
        )
    else:
        fail_counts = pd.Series(dtype=int)
    lines.extend(_format_top_counts(fail_counts))
    lines.append("")
    lines.append("## Mapper Mode")
    mapper_modes = sorted(set(selected_df["space_mapper_mode"].dropna().astype(str).tolist())) if not selected_df.empty else []
    if mapper_modes:
        for mode in mapper_modes:
            lines.append(f"- {mode}")
    else:
        lines.append("- No mapper mode recorded.")
    lines.append("")
    lines.append("## LLM4OPT Position")
    lines.append(
        "- v1 keeps `selector.py` as the decision layer. The default backend is heuristic, and the `llm4opt` role is reserved for future multi-objective budget allocation, seed recycling, and boundary-candidate ranking."
    )
    write_markdown("\n".join(lines) + "\n", config.output_dir / "reports" / "selection_summary.md")
    write_json(
        {
            "generator_backend": config.generator_backend,
            "selector_backend": config.selector_backend,
            "strategy_mode": getattr(config, "strategy_mode", "legacy_abc"),
            "model": config.default_model,
            "llm_provider": getattr(config, "llm_provider", DEFAULT_LLM_PROVIDER),
            "llm_base_url": getattr(config, "llm_base_url", ""),
            "llm_api_key_env": getattr(config, "llm_api_key_env", ""),
            "resume": config.resume,
            "target_unique": config.target_unique,
            "strategy_targets": config.strategy_targets,
            "oversample_factor": config.oversample_factor,
            "adaptive_generation": config.adaptive_generation,
            "adaptive_exploration_fraction": getattr(config, "adaptive_exploration_fraction", 0.0),
            "raw_count": int(raw_count),
            "filtered_count": int(len(filtered_df)),
            "rule_pass_count": int(filtered_df["rule_pass"].sum()) if "rule_pass" in filtered_df.columns else 0,
            "mapped_count": int(len(mapped_df)),
            "selected_count": int(len(selected_df)),
            "final_shortages": shortages,
            "mapper_modes": mapper_modes,
            "max_llm_rounds": config.max_llm_rounds,
            "llm_max_tokens": config.llm_max_tokens,
            "llm_timeout_sec": config.llm_timeout_sec,
            "llm_max_retries": config.llm_max_retries,
            "llm_rate_limit_sec": config.llm_rate_limit_sec,
            "llm_workers": config.llm_workers,
            "early_stop_poor_rounds": getattr(config, "early_stop_poor_rounds", False),
            "early_stop_min_found_rate": getattr(config, "early_stop_min_found_rate", 0.0),
            "early_stop_min_new_found": getattr(config, "early_stop_min_new_found", 0),
            "early_stop_patience": getattr(config, "early_stop_patience", 0),
            "early_stop_reason": getattr(config, "early_stop_reason", ""),
            "llm_raw_dedup": getattr(config, "llm_raw_dedup", False),
            "llm_yield_window_refills": getattr(config, "llm_yield_window_refills", 0),
            "llm_min_strategy_accept_rate": getattr(config, "llm_min_strategy_accept_rate", 0.0),
            "llm_low_yield_cap": getattr(config, "llm_low_yield_cap", 0),
            "llm_seed_rotation": getattr(config, "llm_seed_rotation", True),
            "llm_seed_usage_balancing": getattr(config, "llm_seed_usage_balancing", True),
            "llm_prompt_variation": getattr(config, "llm_prompt_variation", True),
            "llm_diversity_focus": getattr(config, "llm_diversity_focus", True),
            "llm_batch_avoid_recent": getattr(config, "llm_batch_avoid_recent", 0),
            "adaptive_budget_mode": getattr(config, "adaptive_budget_mode", "balanced"),
            "adaptive_quota_mode": getattr(config, "adaptive_quota_mode", "strategy"),
            "refill_budget_mode": getattr(config, "refill_budget_mode", "remaining"),
            "refill_min_budget": getattr(config, "refill_min_budget", 0),
            "refill_budget_multiplier": getattr(config, "refill_budget_multiplier", 1.0),
            "dynamic_probe_per_strategy": getattr(config, "dynamic_probe_per_strategy", 0),
            "dynamic_pause_patience": getattr(config, "dynamic_pause_patience", 0),
            "dynamic_pause_min_raw": getattr(config, "dynamic_pause_min_raw", 0),
            "dynamic_max_cluster_fraction": getattr(config, "dynamic_max_cluster_fraction", 0.0),
            "dynamic_productive_budget_fraction": getattr(config, "dynamic_productive_budget_fraction", 0.0),
            "dynamic_productive_cluster_slack": getattr(config, "dynamic_productive_cluster_slack", 0.0),
            "dynamic_depth_throttle": getattr(config, "dynamic_depth_throttle", True),
            "dynamic_local_throttle_min_multiplier": getattr(config, "dynamic_local_throttle_min_multiplier", 0.0),
            "dynamic_local_throttle_yield_threshold": getattr(config, "dynamic_local_throttle_yield_threshold", 0.0),
            "dynamic_local_throttle_collapse_threshold": getattr(config, "dynamic_local_throttle_collapse_threshold", 0.0),
            "dynamic_open_growth_multiplier": getattr(config, "dynamic_open_growth_multiplier", 0.0),
            "max_active_strategies_per_refill": getattr(config, "max_active_strategies_per_refill", 0),
            "coverage_reserve_fraction": getattr(config, "coverage_reserve_fraction", 0.0),
            "exploration_reserve_fraction": getattr(config, "exploration_reserve_fraction", 0.0),
            "strategy_pause_min_accept_rate": getattr(config, "strategy_pause_min_accept_rate", 0.0),
            "strategy_pause_patience": getattr(config, "strategy_pause_patience", 0),
            "max_candidates_per_prompt": config.max_candidates_per_prompt,
            "prompt_seed_batch_size": config.prompt_seed_batch_size,
            "pubchem_validation": config.pubchem_validation,
            "pubchem_timeout_sec": config.pubchem_timeout_sec,
            "pubchem_max_retries": config.pubchem_max_retries,
            "pubchem_rate_limit_sec": config.pubchem_rate_limit_sec,
            "pubchem_workers": getattr(config, "pubchem_workers", 1),
            "pubchem_stage_recovery_attempts": int(getattr(config, "pubchem_stage_recovery_attempts", 0)),
            "filter_mode": getattr(config, "filter_mode", "incremental"),
            "filter_retry_pending": bool(getattr(config, "filter_retry_pending", False)),
            "keep_all_selected_above_target": bool(getattr(config, "keep_all_selected_above_target", True)),
            "pubchem_status_counts": pubchem_counts,
            "frontier_open_summary_rows": int(len(open_summary)),
        },
        config.output_dir / "reports" / "run_manifest.json",
    )


def _build_frontier_open_reports(selected_df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    if selected_df.empty or "target_strategy" not in selected_df.columns:
        return pd.DataFrame(), pd.DataFrame()
    work = selected_df.copy()
    work["generation_depth"] = work["target_strategy"].fillna("").astype(str).map(_strategy_depth)
    work = work[work["generation_depth"].isin({"frontier", "open"})].copy()
    if work.empty:
        return pd.DataFrame(), pd.DataFrame()

    summary = (
        work.groupby(["generation_depth", "target_strategy", "target_cluster", "smiles_transformer_cluster"], dropna=False)
        .agg(**_frontier_open_agg(work))
        .reset_index()
        .sort_values(["generation_depth", "count"], ascending=[True, False])
    )

    sort_cols = [
        col
        for col in ["generation_depth", "target_strategy", "target_cluster", "selector_score", "exploration_score"]
        if col in work.columns
    ]
    ascending = [True, True, True] + [False] * max(len(sort_cols) - 3, 0)
    examples = work.sort_values(sort_cols, ascending=ascending).groupby(
        ["generation_depth", "target_strategy", "target_cluster", "smiles_transformer_cluster"],
        dropna=False,
    ).head(5)
    keep_cols = [
        col
        for col in [
            "generation_depth",
            "candidate_id",
            "smiles_canonical",
            "target_strategy",
            "target_cluster",
            "smiles_transformer_cluster",
            "target_cluster_rank_in_smiles_space",
            "smiles_transformer_similarity",
            "target_cluster_centroid_similarity",
            "selector_score",
            "exploration_score",
            "nearest_seed_smiles_transformer",
            "pubchem_cids",
            "design_rationale",
        ]
        if col in examples.columns
    ]
    return summary, examples[keep_cols].reset_index(drop=True)


def _frontier_open_agg(df: pd.DataFrame) -> dict[str, tuple[str, object]]:
    agg: dict[str, tuple[str, object]] = {
        "count": ("candidate_id", "size"),
        "strict_hits": ("coverage_strict", "sum"),
        "mean_soft_coverage": ("coverage_score", "mean"),
        "mean_target_rank": ("target_cluster_rank_in_smiles_space", "mean"),
        "mean_nearest_seed_similarity": ("smiles_transformer_similarity", "mean"),
    }
    if "pubchem_status" in df.columns:
        agg["pubchem_found"] = ("pubchem_status", lambda values: int((values == "found").sum()))
    if "novelty_score" in df.columns:
        agg["mean_novelty"] = ("novelty_score", "mean")
    if "exploration_score" in df.columns:
        agg["mean_exploration_score"] = ("exploration_score", "mean")
    return agg


def _strategy_depth(strategy: str) -> str:
    for depth in ("open", "frontier", "boundary", "local"):
        if str(strategy).endswith(f"_{depth}"):
            return depth
    return ""
