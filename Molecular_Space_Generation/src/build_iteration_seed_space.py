from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Iterable, List

import pandas as pd

from Molecular_Space_Definition.src.common.chemistry_utils import canonicalize_smiles

from .io_utils import mkdir_path, read_csv, record_path, resolve_io_path, write_json
from .space_data import load_seed_dataset_with_smiles_clusters
from .config import make_default_config


CORE_COLUMNS = [
    "analysis_id",
    "smiles_canonical",
    "electrolyte_family",
    "mw",
    "n_heavy_atoms",
    "smiles_transformer_cluster_label",
    "seed_origin",
    "parent_candidate_id",
    "parent_generation_run",
    "accepted_iteration",
]


def _canonical_or_empty(smiles: str) -> str:
    try:
        return canonicalize_smiles(str(smiles))
    except Exception:
        return ""


def _prepare_original_seed_rows(seed_csv: Path, space_dir: Path) -> pd.DataFrame:
    config = make_default_config()
    config.seed_csv = seed_csv
    config.space_dir = space_dir
    seed_df = load_seed_dataset_with_smiles_clusters(config).copy()
    if "smiles_canonical" not in seed_df.columns:
        raise ValueError(f"Original seed CSV lacks smiles_canonical: {seed_csv}")
    seed_df["seed_origin"] = seed_df.get("seed_origin", "original")
    seed_df["parent_candidate_id"] = seed_df.get("parent_candidate_id", "")
    seed_df["parent_generation_run"] = seed_df.get("parent_generation_run", "")
    seed_df["accepted_iteration"] = seed_df.get("accepted_iteration", 0)
    return seed_df


def _selected_to_seed_rows(selected_csv: Path, iteration: int, run_label: str) -> pd.DataFrame:
    selected = read_csv(selected_csv).copy()
    if selected.empty:
        return pd.DataFrame(columns=CORE_COLUMNS)
    required = {"smiles_canonical", "rule_pass", "pubchem_status", "smiles_transformer_cluster"}
    missing = sorted(required - set(selected.columns))
    if missing:
        raise ValueError(f"Selected CSV {selected_csv} lacks required columns: {missing}")

    selected = selected[
        (selected["rule_pass"].astype(str).str.lower().isin({"true", "1"}))
        & (selected["pubchem_status"].astype(str) == "found")
        & selected["smiles_transformer_cluster"].notna()
    ].copy()
    selected["smiles_canonical"] = selected["smiles_canonical"].astype(str).map(_canonical_or_empty)
    selected = selected[selected["smiles_canonical"].astype(str).str.len() > 0].copy()
    selected["analysis_id"] = [
        f"gen{iteration:02d}_{idx + 1:06d}"
        for idx in range(len(selected))
    ]
    selected["smiles_transformer_cluster_label"] = (
        pd.to_numeric(selected["smiles_transformer_cluster"], errors="coerce")
        .fillna(-1)
        .astype(int)
    )
    selected["seed_origin"] = f"generated_stage_{iteration}"
    selected["parent_candidate_id"] = selected.get("candidate_id", "")
    selected["parent_generation_run"] = run_label
    selected["accepted_iteration"] = int(iteration)
    if "mw" not in selected.columns:
        selected["mw"] = pd.NA
    if "n_heavy_atoms" not in selected.columns:
        selected["n_heavy_atoms"] = pd.NA
    if "electrolyte_family" not in selected.columns:
        selected["electrolyte_family"] = ""
    return selected


def build_iteration_seed_space(
    *,
    original_seed_csv: Path,
    space_dir: Path,
    selected_csvs: Iterable[Path],
    output_csv: Path,
    iteration: int,
    run_label: str,
    max_generated: int = 0,
) -> pd.DataFrame:
    original = _prepare_original_seed_rows(original_seed_csv, space_dir)
    generated_frames: List[pd.DataFrame] = [
        _selected_to_seed_rows(path, iteration=iteration, run_label=run_label)
        for path in selected_csvs
    ]
    generated = pd.concat(generated_frames, ignore_index=True) if generated_frames else pd.DataFrame()
    if max_generated > 0 and not generated.empty:
        generated = generated.head(int(max_generated)).copy()

    merged = pd.concat([original, generated], ignore_index=True, sort=False)
    merged["smiles_canonical"] = merged["smiles_canonical"].astype(str).map(_canonical_or_empty)
    merged = merged[merged["smiles_canonical"].astype(str).str.len() > 0].copy()
    merged = merged.drop_duplicates(subset=["smiles_canonical"], keep="first").reset_index(drop=True)

    for column in CORE_COLUMNS:
        if column not in merged.columns:
            merged[column] = ""
    ordered_cols = CORE_COLUMNS + [column for column in merged.columns if column not in CORE_COLUMNS]
    mkdir_path(output_csv.parent)
    merged[ordered_cols].to_csv(resolve_io_path(output_csv), index=False)

    generated_count = int((merged["seed_origin"].astype(str) != "original").sum())
    write_json(
        {
            "iteration": int(iteration),
            "run_label": run_label,
            "original_seed_csv": record_path(original_seed_csv),
            "space_dir": record_path(space_dir),
            "selected_csvs": [record_path(path) for path in selected_csvs],
            "output_csv": record_path(output_csv),
            "total_seed_count": int(len(merged)),
            "original_seed_count": int((merged["seed_origin"].astype(str) == "original").sum()),
            "generated_seed_count": generated_count,
            "unique_smiles_count": int(merged["smiles_canonical"].nunique()),
        },
        output_csv.with_suffix(".manifest.json"),
    )
    return merged


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Build an iteration seed CSV from original seeds plus accepted generated molecules.")
    parser.add_argument("--original-seed-csv", required=True)
    parser.add_argument("--space-dir", required=True)
    parser.add_argument("--selected-csv", action="append", required=True)
    parser.add_argument("--output-csv", required=True)
    parser.add_argument("--iteration", type=int, required=True)
    parser.add_argument("--run-label", default="")
    parser.add_argument("--max-generated", type=int, default=0)
    return parser


def main() -> None:
    args = build_arg_parser().parse_args()
    selected_csvs = [Path(value).resolve() for value in args.selected_csv]
    output = Path(args.output_csv).resolve()
    frame = build_iteration_seed_space(
        original_seed_csv=Path(args.original_seed_csv).resolve(),
        space_dir=Path(args.space_dir).resolve(),
        selected_csvs=selected_csvs,
        output_csv=output,
        iteration=int(args.iteration),
        run_label=str(args.run_label or f"iteration_{args.iteration}"),
        max_generated=int(args.max_generated),
    )
    print(json.dumps({"output_csv": str(output), "rows": int(len(frame))}, ensure_ascii=False))


if __name__ == "__main__":
    main()
