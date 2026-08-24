from __future__ import annotations

from typing import Dict, List

import numpy as np
import pandas as pd

from .config import GenerationConfig
from .io_utils import write_csv
from .space_data import load_seed_dataset_with_smiles_clusters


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


def _strategy_cluster_selection_quotas(config: GenerationConfig) -> Dict[str, Dict[int, int]]:
    seed_df = load_seed_dataset_with_smiles_clusters(config)
    quotas: Dict[str, Dict[int, int]] = {}
    for strategy, strategy_quota in config.strategy_targets.items():
        target_clusters = [int(cluster_id) for cluster_id in config.strategy_templates[strategy]["target_clusters"]]
        cluster_weights = {
            cluster_id: float(len(seed_df[seed_df["smiles_transformer_cluster_label"] == cluster_id]))
            for cluster_id in target_clusters
        }
        quotas[strategy] = _allocate_integer_quotas(
            total=int(strategy_quota),
            weights=cluster_weights,
            ensure_minimum_one=int(strategy_quota) >= len(target_clusters),
        )
    return quotas


def _compute_scores(df: pd.DataFrame) -> pd.DataFrame:
    work = df.copy()
    for column, default in [
        ("smiles_transformer_similarity", 0.0),
        ("target_strategy", ""),
        ("target_cluster", np.nan),
        ("smiles_transformer_cluster", np.nan),
        ("smiles_transformer_non_noise_cluster_count", 0.0),
        ("target_cluster_rank_in_smiles_space", np.nan),
        ("target_cluster_centroid_similarity", np.nan),
        ("ecfp_similarity", 0.0),
    ]:
        if column not in work.columns:
            work[column] = default
    smiles_similarity = work["smiles_transformer_similarity"].fillna(0.0).clip(0.0, 1.0)
    work["novelty_score"] = 1.0 - smiles_similarity
    depth = work["target_strategy"].fillna("").astype(str).map(_strategy_depth)
    target_cluster_numeric = pd.to_numeric(work["target_cluster"], errors="coerce")
    mapped_cluster_numeric = pd.to_numeric(work["smiles_transformer_cluster"], errors="coerce")
    work["coverage_strict"] = (target_cluster_numeric == mapped_cluster_numeric).astype(float)

    cluster_count = work["smiles_transformer_non_noise_cluster_count"].fillna(0.0)
    rank = work["target_cluster_rank_in_smiles_space"]
    rank_score = pd.Series(0.0, index=work.index, dtype=float)
    valid_rank_mask = rank.notna() & (cluster_count > 0)
    rank_score.loc[valid_rank_mask] = 1.0 - (
        (rank.loc[valid_rank_mask] - 1.0)
        / (cluster_count.loc[valid_rank_mask] - 1.0).replace(0.0, 1.0)
    )
    rank_score = rank_score.clip(0.0, 1.0)
    centroid_score = ((work["target_cluster_centroid_similarity"].fillna(-1.0) + 1.0) / 2.0).clip(0.0, 1.0)

    work["coverage_score"] = 0.7 * rank_score + 0.3 * centroid_score
    work["rank_band_score"] = _rank_band_score(rank)
    work["open_rank_band_score"] = _open_rank_band_score(rank)
    work["moderate_novelty_score"] = _moderate_novelty_score(smiles_similarity, center=0.58, width=0.26)
    work["frontier_novelty_score"] = _moderate_novelty_score(smiles_similarity, center=0.68, width=0.22)
    work["open_novelty_score"] = _moderate_novelty_score(smiles_similarity, center=0.90, width=0.12)
    work["seed_copy_penalty"] = _seed_copy_penalty(smiles_similarity)
    work["exploration_score"] = (
        0.42 * work["open_rank_band_score"]
        + 0.34 * work["open_novelty_score"]
        + 0.16 * work["coverage_score"]
        + 0.08 * work["ecfp_similarity"].fillna(0.0).clip(0.0, 1.0)
        - 0.24 * work["seed_copy_penalty"]
    ).clip(0.0, 1.0)
    work["consistency_score"] = np.nan
    work["validity_score"] = 1.0
    default_score = (
        0.50 * work["coverage_score"]
        + 0.20 * work["coverage_strict"]
        + 0.20 * work["ecfp_similarity"].fillna(0.0).clip(0.0, 1.0)
        + 0.10 * work["novelty_score"]
    )
    frontier_score = (
        0.38 * work["rank_band_score"]
        + 0.24 * work["frontier_novelty_score"]
        + 0.22 * work["coverage_score"]
        + 0.10 * work["ecfp_similarity"].fillna(0.0).clip(0.0, 1.0)
        + 0.03 * work["coverage_strict"]
        - 0.14 * work["seed_copy_penalty"]
    ).clip(0.0, 1.0)
    work["selector_score"] = default_score
    work.loc[depth == "frontier", "selector_score"] = frontier_score.loc[depth == "frontier"]
    work.loc[depth == "open", "selector_score"] = work.loc[depth == "open", "exploration_score"]
    if work.empty:
        work["selection_reason"] = pd.Series(dtype=object)
    else:
        work["selection_reason"] = work.apply(
            lambda row: (
                f"requested_cluster={row['target_cluster']};"
                f"mapped_cluster={row['smiles_transformer_cluster']};"
                f"target_cluster_rank={row['target_cluster_rank_in_smiles_space']};"
                f"strict_hit={int(row['coverage_strict'])};"
                f"exploration_score={row['exploration_score']:.3f};"
                f"selector_backend=heuristic"
            ),
            axis=1,
        )
    return work


def _sort_for_selection(df: pd.DataFrame) -> pd.DataFrame:
    return df.sort_values(
        ["selector_score", "exploration_score", "coverage_strict", "coverage_score", "ecfp_similarity", "novelty_score"],
        ascending=False,
    )


def _select_by_quota(df: pd.DataFrame, strategy_quotas: Dict[str, int], cluster_quotas: Dict[str, Dict[int, int]]) -> pd.DataFrame:
    selected_frames: List[pd.DataFrame] = []
    for strategy, quota in strategy_quotas.items():
        if quota <= 0:
            continue
        subset = df[df["target_strategy"] == strategy].copy()
        if subset.empty:
            continue
        subset = _sort_for_selection(subset)
        picked_indices: set[int] = set()
        per_cluster_frames: List[pd.DataFrame] = []
        for cluster_id, cluster_quota in cluster_quotas.get(strategy, {}).items():
            if cluster_quota <= 0:
                continue
            cluster_subset = subset[subset["target_cluster"].astype(int) == int(cluster_id)]
            cluster_subset = cluster_subset[~cluster_subset.index.isin(picked_indices)]
            cluster_subset = _sort_for_selection(cluster_subset)
            picked = cluster_subset.head(cluster_quota)
            if not picked.empty:
                per_cluster_frames.append(picked)
                picked_indices.update(int(index) for index in picked.index.tolist())

        current_count = sum(len(frame) for frame in per_cluster_frames)
        if current_count < quota:
            remainder = subset[~subset.index.isin(picked_indices)]
            remainder = _sort_for_selection(remainder)
            refill = remainder.head(quota - current_count)
            if not refill.empty:
                per_cluster_frames.append(refill)

        if per_cluster_frames:
            selected_frames.append(pd.concat(per_cluster_frames, ignore_index=False))

    if not selected_frames:
        return df.iloc[0:0].copy()
    selected = pd.concat(selected_frames, ignore_index=False)
    selected = _sort_for_selection(selected).reset_index(drop=True)
    return selected


def llm4opt_stub_summary(df: pd.DataFrame, quotas: Dict[str, int]) -> Dict[str, object]:
    shortages = {}
    for strategy, quota in quotas.items():
        current = int((df["target_strategy"] == strategy).sum())
        shortages[strategy] = max(quota - current, 0)
    return {
        "backend": "llm4opt_stub",
        "coverage_gaps": shortages,
        "budget_recommendation": quotas,
        "note": "v1 stub: reserves the interface for future LLM-driven multi-objective planning.",
    }


def select_candidates(mapped_df: pd.DataFrame, config: GenerationConfig) -> pd.DataFrame:
    if mapped_df.empty:
        selected = _compute_scores(mapped_df.iloc[0:0].copy())
        write_csv(selected, config.output_dir / "final" / "candidates_selected_20k.csv")
        return selected
    if "rule_pass" not in mapped_df.columns:
        mapped_df = mapped_df.copy()
        mapped_df["rule_pass"] = False
    valid_df = mapped_df[mapped_df["rule_pass"]].copy()
    scored = _compute_scores(valid_df)
    if getattr(config, "strategy_mode", "legacy_abc") == "cluster":
        selected = _select_cluster_mode(scored, config)
    else:
        cluster_quotas = _strategy_cluster_selection_quotas(config)
        selected = _select_by_quota(scored, config.strategy_targets, cluster_quotas)
    write_csv(selected, config.output_dir / "final" / "candidates_selected_20k.csv")
    return selected


def _select_cluster_mode(scored: pd.DataFrame, config: GenerationConfig) -> pd.DataFrame:
    if scored.empty:
        return scored.iloc[0:0].copy()
    if bool(getattr(config, "keep_all_selected_above_target", True)):
        return _sort_for_selection(scored).reset_index(drop=True)
    seed_df = load_seed_dataset_with_smiles_clusters(config)
    target_clusters = sorted(
        int(cluster)
        for cluster in seed_df["smiles_transformer_cluster_label"].dropna().astype(int).unique().tolist()
        if int(cluster) != -1
    )
    cluster_weights = {
        cluster: float(len(seed_df[seed_df["smiles_transformer_cluster_label"].astype(int) == cluster]))
        for cluster in target_clusters
    }
    cluster_quotas = _allocate_integer_quotas(
        int(config.target_unique),
        cluster_weights,
        ensure_minimum_one=int(config.target_unique) >= len(target_clusters),
    )
    selected_frames: List[pd.DataFrame] = []
    picked_indices: set[int] = set()
    for cluster, quota in cluster_quotas.items():
        subset = scored[pd.to_numeric(scored["target_cluster"], errors="coerce") == int(cluster)]
        subset = subset[~subset.index.isin(picked_indices)]
        picked = _sort_for_selection(subset).head(int(quota))
        if not picked.empty:
            selected_frames.append(picked)
            picked_indices.update(int(index) for index in picked.index.tolist())
    current = sum(len(frame) for frame in selected_frames)
    if current < int(config.target_unique):
        remainder = scored[~scored.index.isin(picked_indices)]
        refill = _sort_for_selection(remainder).head(int(config.target_unique) - current)
        if not refill.empty:
            selected_frames.append(refill)
    if not selected_frames:
        return scored.iloc[0:0].copy()
    return _sort_for_selection(pd.concat(selected_frames, ignore_index=False)).reset_index(drop=True)


def _strategy_depth(strategy: str) -> str:
    for depth in ("open", "frontier", "boundary", "local"):
        if str(strategy).endswith(f"_{depth}"):
            return depth
    return ""


def _rank_band_score(rank: pd.Series) -> pd.Series:
    values = pd.to_numeric(rank, errors="coerce")
    score = pd.Series(0.0, index=rank.index, dtype=float)
    score.loc[values == 1] = 0.30
    score.loc[values.between(2, 4, inclusive="both")] = 1.0
    score.loc[values.between(5, 6, inclusive="both")] = 0.70
    score.loc[values.between(7, 8, inclusive="both")] = 0.35
    return score


def _open_rank_band_score(rank: pd.Series) -> pd.Series:
    values = pd.to_numeric(rank, errors="coerce")
    score = pd.Series(0.0, index=rank.index, dtype=float)
    score.loc[values == 1] = 0.06
    score.loc[values == 2] = 0.55
    score.loc[values.between(3, 6, inclusive="both")] = 1.0
    score.loc[values.between(7, 10, inclusive="both")] = 0.60
    score.loc[values > 10] = 0.25
    return score


def _moderate_novelty_score(similarity: pd.Series, center: float, width: float) -> pd.Series:
    values = pd.to_numeric(similarity, errors="coerce").fillna(0.0).clip(0.0, 1.0)
    return (1.0 - ((values - float(center)).abs() / max(float(width), 1e-6))).clip(0.0, 1.0)


def _seed_copy_penalty(similarity: pd.Series) -> pd.Series:
    values = pd.to_numeric(similarity, errors="coerce").fillna(0.0).clip(0.0, 1.0)
    penalty = ((values - 0.86) / 0.14).clip(0.0, 1.0)
    return penalty
