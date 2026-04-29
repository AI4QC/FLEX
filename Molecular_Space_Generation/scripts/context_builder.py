from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Any, Dict, List

import pandas as pd

from .config import GenerationConfig
from .io_utils import path_exists, read_csv, read_json, write_json


def _normalize_roles(value: Any) -> List[str]:
    if pd.isna(value):
        return []
    text = str(value).strip()
    if not text:
        return []
    return [item.strip() for item in text.split(";") if item.strip()]


def _load_method_assets(space_dir: Path) -> Dict[str, Dict[str, Any]]:
    data_dir = space_dir / "data"
    return {
        "dataset_summary": read_json(data_dir / "dataset_summary.json"),
        "method_summary": read_json(data_dir / "method_summary.json"),
        "quality_summary": read_json(
            data_dir / "quality_assessment" / "method_quality_summary.json"
        ),
    }
def _resolve_method_file(config: GenerationConfig, method_name: str, filename: str) -> Path:
    method_dir = _resolve_method_dir(config, method_name)
    candidate = method_dir / filename
    if path_exists(candidate):
        return candidate
    raise FileNotFoundError(
        f"Required method file not found for {method_name}: {candidate}"
    )


def _resolve_method_dir(config: GenerationConfig, method_name: str) -> Path:
    selected_data_dir = config.space_dir / "data"
    fallback_map = {
        "smiles_transformer": (
            selected_data_dir / "smiles_transformer_pretrained",
            config.space_dir.parent / "Smiles_LLM" / "smiles_transformer_pretrained" / "data",
        ),
        "gnn": (
            selected_data_dir / "gnn_grover",
            config.space_dir.parent / "GNN" / "pretrained_grover_graph" / "data",
        ),
        "ecfp": (
            selected_data_dir / "ecfp",
            config.space_dir.parent / "ECFP" / "morgan_radius2_2048bits" / "data",
        ),
    }
    preferred, fallback = fallback_map[method_name]
    required = {
        "smiles_transformer": "smiles_transformer_cluster_summary.csv",
        "gnn": "gnn_cluster_summary.csv",
        "ecfp": "ecfp_cluster_summary.csv",
    }[method_name]
    if path_exists(preferred / required):
        return preferred
    return fallback


def build_generation_context(config: GenerationConfig) -> Dict[str, Any]:
    df = read_csv(config.seed_csv)
    if "roles" in df.columns:
        df["roles_list"] = df["roles"].apply(_normalize_roles)
    else:
        df["roles_list"] = [[] for _ in range(len(df))]

    family_counts = (
        df["electrolyte_family"].value_counts().sort_index().to_dict()
        if "electrolyte_family" in df.columns
        else {}
    )
    method_assets = _load_method_assets(config.space_dir)

    cluster_sources = {
        "smiles_transformer": _resolve_method_dir(config, "smiles_transformer"),
        "gnn": _resolve_method_dir(config, "gnn"),
        "ecfp": _resolve_method_dir(config, "ecfp"),
    }
    cluster_context: Dict[str, List[Dict[str, Any]]] = {}
    representative_index: Dict[str, Dict[str, List[Dict[str, Any]]]] = {}

    for method_name, source_dir in cluster_sources.items():
        prefix = "smiles_transformer" if method_name == "smiles_transformer" else method_name
        summary_df = read_csv(_resolve_method_file(config, method_name, f"{prefix}_cluster_summary.csv"))
        reps_df = read_csv(_resolve_method_file(config, method_name, f"{prefix}_representatives.csv"))
        cluster_context[method_name] = summary_df.to_dict(orient="records")

        by_cluster: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
        for row in reps_df.to_dict(orient="records"):
            by_cluster[str(row["cluster_label"])].append(row)
        representative_index[method_name] = dict(by_cluster)

    context = {
        "seed_csv": str(config.seed_csv),
        "n_seed_molecules": int(len(df)),
        "family_counts": {str(k): int(v) for k, v in family_counts.items()},
        "dataset_summary": method_assets["dataset_summary"],
        "method_summary": method_assets["method_summary"],
        "quality_summary": method_assets["quality_summary"],
        "cluster_summaries": cluster_context,
        "representatives": representative_index,
    }
    write_json(context, config.output_dir / "context" / "generation_context.json")
    return context
