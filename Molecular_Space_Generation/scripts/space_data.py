from __future__ import annotations

from pathlib import Path
from typing import Dict, List

import pandas as pd

from .config import GenerationConfig
from .io_utils import path_exists, read_csv


def _resolve_smiles_data_dir(config: GenerationConfig) -> Path:
    preferred = config.space_dir / "data" / "st"
    legacy_preferred = config.space_dir / "data" / "smiles_transformer_pretrained"
    fallback = config.space_dir.parent / "Smiles_LLM" / "smiles_transformer_pretrained" / "data"
    required = "smiles_transformer_projection.csv"
    if path_exists(preferred / required):
        return preferred
    if path_exists(legacy_preferred / required):
        return legacy_preferred
    if path_exists(fallback / required):
        return fallback
    raise FileNotFoundError(
        "SMILES Transformer space assets are missing. Expected "
        f"{preferred / required}, {legacy_preferred / required}, or {fallback / required}."
    )


def resolve_smiles_space_file(config: GenerationConfig, filename: str) -> Path:
    return _resolve_smiles_data_dir(config) / filename


def load_seed_dataset_with_smiles_clusters(config: GenerationConfig) -> pd.DataFrame:
    seed_df = read_csv(config.seed_csv).copy()
    if "smiles_transformer_cluster_label" in seed_df.columns:
        seed_df["smiles_transformer_cluster_label"] = (
            pd.to_numeric(seed_df["smiles_transformer_cluster_label"], errors="coerce")
            .fillna(-1)
            .astype(int)
        )
        return seed_df
    projection = read_csv(resolve_smiles_space_file(config, "smiles_transformer_projection.csv")).copy()
    projection = projection.rename(
        columns={
            "cluster_label": "smiles_transformer_cluster_label",
            "cluster_confidence": "smiles_transformer_cluster_confidence",
            "cluster_assignment_stage": "smiles_transformer_cluster_assignment_stage",
        }
    )
    merge_cols: List[str] = [
        "analysis_id",
        "smiles_transformer_cluster_label",
        "smiles_transformer_cluster_confidence",
        "smiles_transformer_cluster_assignment_stage",
    ]
    available_cols = [column for column in merge_cols if column in projection.columns]
    merged = seed_df.merge(projection[available_cols], on="analysis_id", how="left")
    if "smiles_transformer_cluster_label" in merged.columns:
        merged["smiles_transformer_cluster_label"] = (
            pd.to_numeric(merged["smiles_transformer_cluster_label"], errors="coerce")
            .fillna(-1)
            .astype(int)
        )
    return merged


def load_smiles_cluster_summary_map(config: GenerationConfig) -> Dict[int, Dict[str, object]]:
    summary_df = read_csv(resolve_smiles_space_file(config, "smiles_transformer_cluster_summary.csv"))
    summary_df["cluster_label"] = pd.to_numeric(summary_df["cluster_label"], errors="coerce").fillna(-1).astype(int)
    return {
        int(row["cluster_label"]): row
        for row in summary_df.to_dict(orient="records")
    }
