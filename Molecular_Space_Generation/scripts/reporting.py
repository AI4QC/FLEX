from __future__ import annotations

import pandas as pd

from .config import GenerationConfig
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

    lines = ["# Selection Summary", ""]
    lines.append(f"- Raw proposals: {raw_count}")
    lines.append(f"- Filtered rows: {len(filtered_df)}")
    lines.append(f"- Rule-passing rows: {int(filtered_df['rule_pass'].sum())}")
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
    lines.append("## PubChem Validation")
    if not pubchem_counts:
        lines.append("- No PubChem status recorded.")
    else:
        for status, count in sorted(pubchem_counts.items()):
            lines.append(f"- {status}: {count}")
    lines.append("")
    lines.append("## Failure Reasons")
    fail_counts = (
        filtered_df.loc[~filtered_df["rule_pass"], "rule_fail_reason"]
        .value_counts()
        .sort_values(ascending=False)
    )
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
            "model": config.default_model,
            "resume": config.resume,
            "target_unique": config.target_unique,
            "strategy_targets": config.strategy_targets,
            "oversample_factor": config.oversample_factor,
            "adaptive_generation": config.adaptive_generation,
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
            "max_candidates_per_prompt": config.max_candidates_per_prompt,
            "prompt_seed_batch_size": config.prompt_seed_batch_size,
            "pubchem_validation": config.pubchem_validation,
            "pubchem_timeout_sec": config.pubchem_timeout_sec,
            "pubchem_max_retries": config.pubchem_max_retries,
            "pubchem_rate_limit_sec": config.pubchem_rate_limit_sec,
            "pubchem_status_counts": pubchem_counts,
        },
        config.output_dir / "reports" / "run_manifest.json",
    )
