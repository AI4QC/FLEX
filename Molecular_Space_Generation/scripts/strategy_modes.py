from __future__ import annotations

from typing import Dict

from .config import GenerationConfig
from .space_data import load_seed_dataset_with_smiles_clusters


CLUSTER_DEPTH_WEIGHTS = {
    "local": 0.23,
    "boundary": 0.27,
    "frontier": 0.25,
    "open": 0.25,
}

DEPTH_INTENT = {
    "local": "cluster-neighborhood generation",
    "boundary": "adjacent chemical-space exploration",
    "frontier": "cluster-edge low-density probing",
    "open": "controlled sparse-space exploration",
}


def _allocate_integer_targets(total: int, weights: Dict[str, float]) -> Dict[str, int]:
    keys = list(weights)
    if total <= 0 or not keys:
        return {key: 0 for key in keys}
    weight_sum = sum(max(float(value), 0.0) for value in weights.values())
    if weight_sum <= 0:
        weights = {key: 1.0 for key in keys}
        weight_sum = float(len(keys))
    exact = {key: total * max(float(weights[key]), 0.0) / weight_sum for key in keys}
    floors = {key: int(exact[key]) for key in keys}
    leftover = total - sum(floors.values())
    ranked = sorted(((exact[key] - floors[key], key) for key in keys), key=lambda item: (-item[0], item[1]))
    for _, key in ranked[:leftover]:
        floors[key] += 1
    return floors


def configure_cluster_centric_strategies(config: GenerationConfig) -> None:
    seed_df = load_seed_dataset_with_smiles_clusters(config)
    cluster_col = "smiles_transformer_cluster_label"
    non_noise = seed_df[pd_numeric(seed_df[cluster_col]) != -1].copy()
    cluster_sizes = {
        int(cluster_id): int(count)
        for cluster_id, count in non_noise[cluster_col].astype(int).value_counts().sort_index().items()
    }
    strategy_weights: Dict[str, float] = {}
    strategy_templates: Dict[str, Dict[str, object]] = {}
    for cluster_id, cluster_size in cluster_sizes.items():
        for depth, depth_weight in CLUSTER_DEPTH_WEIGHTS.items():
            strategy_key = f"cl{cluster_id:02d}_{depth}"
            strategy_weights[strategy_key] = float(cluster_size) * float(depth_weight)
            strategy_templates[strategy_key] = {
                "name": f"cluster_{cluster_id}_{depth}",
                "target_clusters": [int(cluster_id)],
                "generation_depth": depth,
                "corroboration": {"gnn": [], "ecfp": []},
                "allowed_edits": [
                    "valid fluorinated electrolyte-like SMILES generation",
                    DEPTH_INTENT.get(depth, "cluster-aware molecular variation"),
                    "sparse-region PubChem-like exploration; seed molecules define relevance, not templates"
                    if depth == "open"
                    else "cluster-aware molecular variation",
                ],
                "forbidden_patterns": [
                    "invalid_smiles",
                    "charged_or_salt_like_output",
                    "multi_fragment_output",
                    "exact_seed_copy",
                ],
            }
    config.strategy_templates = strategy_templates
    config.strategy_targets = _allocate_integer_targets(int(config.target_unique), strategy_weights)


def pd_numeric(series):
    import pandas as pd

    return pd.to_numeric(series, errors="coerce").fillna(-1).astype(int)
