"""Build candidate cards for LLM virtual screening.

This script does not call any LLM. It creates a constrained candidate-card pool
from the completed 24,327-molecule space and attaches available DFT labels plus
private MD columns for audit. Current model-facing batches hide all MD fields.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Iterable

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parents[2]


def _record(path: Path) -> str:
    """Render an input path for the manifest.

    Repo-relative for anything inside the repository, so the record reads the same
    on any machine. Anything outside is named by role only: this repository is
    published, and an external input's directory layout is the other project's to
    disclose, not ours. A checksum for a file we do not ship could not be verified
    from a clone anyway, so recording where it sat buys nothing and gives away the
    shape of a private tree.
    """
    resolved = Path(path).resolve(strict=False)
    try:
        return resolved.relative_to(ROOT).as_posix()
    except ValueError:
        return "<external input, not distributed with this repository>"


DEFAULT_ANALYSIS = ROOT / "Molecular_Space_Definition/outputs/space_analysis/stage_10_expanded_24327/data/analysis_dataset.csv"
DEFAULT_PROJECTION = ROOT / "Molecular_Space_Definition/outputs/space_analysis/stage_10_expanded_24327/data/st/smiles_transformer_projection.csv"
DEFAULT_AUTODFT = ROOT / "LLM_Virtual_Screening/data/external/autodft_database_clean.csv"
DEFAULT_AUTOMD = ROOT / "LLM_Virtual_Screening/data/external/automd_master_results.csv"
DEFAULT_STAGE_DFT = ROOT / (
    "LLM_Virtual_Screening/data/dft_labels/"
    "dft_ml_library_stage01_10_final_20260613/"
    "dft_ml_library_stage01_10_final_20260613/"
    "dft_ml_library_stage01_10_final_20260613.csv"
)
DEFAULT_OUTPUT_DIR = ROOT / "LLM_Virtual_Screening/data/candidate_pool"
TARGET_ID = "long_life_li_metal_battery_additive"


def load_csv(path: Path, required: bool = True) -> pd.DataFrame:
    if not path.exists():
        if required:
            raise FileNotFoundError(path)
        return pd.DataFrame()
    return pd.read_csv(path)


def first_existing(columns: Iterable[str], df: pd.DataFrame) -> str | None:
    for column in columns:
        if column in df.columns:
            return column
    return None


def normalize_smiles_key(series: pd.Series) -> pd.Series:
    return series.fillna("").astype(str).str.strip()


def attach_seed_dft(pool: pd.DataFrame, autodft: pd.DataFrame) -> pd.DataFrame:
    if autodft.empty:
        return pool
    dft_smiles_col = first_existing(["SMILES", "smiles", "seed_smiles"], autodft)
    if not dft_smiles_col:
        return pool

    dft_cols = [
        dft_smiles_col,
        "dataset_status",
        "HOMO_eV",
        "LUMO_eV",
        "gap_eV",
        "dipole_moment_debye",
        "esp_max_kcal_mol",
        "esp_min_kcal_mol",
        "esp_variance_kcal2_mol2",
        "volume_ang3",
    ]
    dft_cols = [col for col in dft_cols if col in autodft.columns]
    dft = autodft[dft_cols].copy()
    dft["smiles_key"] = normalize_smiles_key(dft[dft_smiles_col])
    dft = dft.drop(columns=[dft_smiles_col]).drop_duplicates("smiles_key")
    dft = dft.rename(columns={"dataset_status": "status"})
    dft["source"] = "seed_autodft"
    dft["stage"] = None
    dft["generated_pool_index"] = np.nan
    dft = dft.add_prefix("seed_dft_").rename(columns={"seed_dft_smiles_key": "smiles_key"})
    return pool.merge(dft, on="smiles_key", how="left")


def attach_stage_dft(pool: pd.DataFrame, stage_dft: pd.DataFrame) -> pd.DataFrame:
    if stage_dft.empty:
        return pool
    dft_smiles_col = first_existing(["smiles", "SMILES", "smiles_original"], stage_dft)
    if not dft_smiles_col:
        return pool

    dft_cols = [
        dft_smiles_col,
        "dft_status",
        "stage",
        "generated_pool_index",
        "pool_id",
        "ml_id",
        "HOMO_eV",
        "LUMO_eV",
        "gap_eV",
        "dipole_moment_debye",
        "esp_max_kcal_mol",
        "esp_min_kcal_mol",
        "esp_variance_kcal2_mol2",
        "volume_ang3",
    ]
    dft_cols = [col for col in dft_cols if col in stage_dft.columns]
    dft = stage_dft[dft_cols].copy()
    dft["smiles_key"] = normalize_smiles_key(dft[dft_smiles_col])
    dft = dft.drop(columns=[dft_smiles_col]).drop_duplicates("smiles_key")
    dft = dft.rename(columns={"dft_status": "status"})
    dft["source"] = "stage_expansion_autodft"
    dft = dft.add_prefix("stage_dft_").rename(columns={"stage_dft_smiles_key": "smiles_key"})
    return pool.merge(dft, on="smiles_key", how="left")


def coalesce_dft_columns(pool: pd.DataFrame) -> pd.DataFrame:
    out = pool.copy()
    fields = [
        "status",
        "source",
        "stage",
        "generated_pool_index",
        "pool_id",
        "ml_id",
        "HOMO_eV",
        "LUMO_eV",
        "gap_eV",
        "dipole_moment_debye",
        "esp_max_kcal_mol",
        "esp_min_kcal_mol",
        "esp_variance_kcal2_mol2",
        "volume_ang3",
    ]
    for field in fields:
        stage_col = f"stage_dft_{field}"
        seed_col = f"seed_dft_{field}"
        output_col = f"dft_{field}" if field != "status" else "dft_dataset_status"
        if stage_col in out.columns and seed_col in out.columns:
            out[output_col] = out[stage_col].combine_first(out[seed_col])
        elif stage_col in out.columns:
            out[output_col] = out[stage_col]
        elif seed_col in out.columns:
            out[output_col] = out[seed_col]
    return out


def build_pool(args: argparse.Namespace) -> pd.DataFrame:
    analysis = load_csv(args.analysis_csv)
    projection = load_csv(args.projection_csv)
    autodft = load_csv(args.autodft_csv, required=False)
    stage_dft = load_csv(args.stage_dft_csv, required=False)
    automd = load_csv(args.automd_csv, required=False)

    required_analysis = {"analysis_id", "smiles_canonical", "formula", "electrolyte_family"}
    missing = sorted(required_analysis - set(analysis.columns))
    if missing:
        raise ValueError(f"analysis dataset missing columns: {missing}")

    pool = analysis.copy()
    pool["smiles_key"] = normalize_smiles_key(pool["smiles_canonical"])

    projection_cols = [
        "analysis_id",
        "x",
        "y",
        "cluster_label",
        "cluster_confidence",
        "local_density_score",
        "top_neighbor_ids",
    ]
    projection_cols = [col for col in projection_cols if col in projection.columns]
    if projection_cols:
        pool = pool.merge(
            projection[projection_cols].drop_duplicates("analysis_id"),
            on="analysis_id",
            how="left",
        )

    pool = attach_seed_dft(pool, autodft)
    pool = attach_stage_dft(pool, stage_dft)
    pool = coalesce_dft_columns(pool)

    if not automd.empty:
        md_smiles_col = first_existing(["seed_smiles", "SMILES", "smiles"], automd)
        if md_smiles_col:
            md_cols = [
                md_smiles_col,
                "Density_Mean",
                "Potential_Mean",
                "Enthalpy_Mean",
                "Volume_Mean",
                "SelfDiffusion_Mean",
                "RDF_CoordinationNumber_Mean",
            ]
            md_cols = [col for col in md_cols if col in automd.columns]
            md = automd[md_cols].copy()
            md["smiles_key"] = normalize_smiles_key(md[md_smiles_col])
            md = md.drop(columns=[md_smiles_col]).drop_duplicates("smiles_key")
            md = md.add_prefix("md_").rename(columns={"md_smiles_key": "smiles_key"})
            pool = pool.merge(md, on="smiles_key", how="left")

    pool.insert(0, "candidate_id", [f"VS_C{i:05d}" for i in range(1, len(pool) + 1)])
    pool["target_id"] = TARGET_ID
    pool["candidate_pool_version"] = args.version

    keep_cols = [
        "candidate_id",
        "target_id",
        "candidate_pool_version",
        "analysis_id",
        "name",
        "smiles_canonical",
        "formula",
        "roles",
        "electrolyte_family",
        "mw",
        "n_atoms",
        "n_heavy_atoms",
        "formal_charge",
        "n_fluorine",
        "n_oxygen",
        "n_nitrogen",
        "n_sulfur",
        "x",
        "y",
        "cluster_label",
        "cluster_confidence",
        "local_density_score",
        "top_neighbor_ids",
        "dft_dataset_status",
        "dft_source",
        "dft_stage",
        "dft_generated_pool_index",
        "dft_pool_id",
        "dft_ml_id",
        "dft_HOMO_eV",
        "dft_LUMO_eV",
        "dft_gap_eV",
        "dft_dipole_moment_debye",
        "dft_esp_max_kcal_mol",
        "dft_esp_min_kcal_mol",
        "dft_esp_variance_kcal2_mol2",
        "dft_volume_ang3",
        "md_Density_Mean",
        "md_Potential_Mean",
        "md_Enthalpy_Mean",
        "md_Volume_Mean",
        "md_SelfDiffusion_Mean",
        "md_RDF_CoordinationNumber_Mean",
    ]
    keep_cols = [col for col in keep_cols if col in pool.columns]
    return pool[keep_cols]


def write_jsonl(df: pd.DataFrame, path: Path) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for record in df.where(pd.notna(df), None).to_dict(orient="records"):
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--analysis-csv", type=Path, default=DEFAULT_ANALYSIS)
    parser.add_argument("--projection-csv", type=Path, default=DEFAULT_PROJECTION)
    parser.add_argument("--autodft-csv", type=Path, default=DEFAULT_AUTODFT)
    parser.add_argument("--stage-dft-csv", type=Path, default=DEFAULT_STAGE_DFT)
    parser.add_argument("--automd-csv", type=Path, default=DEFAULT_AUTOMD)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--version", default="v004")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    args.output_dir.mkdir(parents=True, exist_ok=True)

    pool = build_pool(args)
    csv_path = args.output_dir / f"candidate_cards_{args.version}.csv"
    jsonl_path = args.output_dir / f"candidate_cards_{args.version}.jsonl"
    manifest_path = args.output_dir / "candidate_pool_manifest.json"

    pool.to_csv(csv_path, index=False)
    write_jsonl(pool, jsonl_path)

    manifest = {
        "version": args.version,
        "target_id": TARGET_ID,
        "n_candidates": int(len(pool)),
        "analysis_csv": _record(args.analysis_csv),
        "projection_csv": _record(args.projection_csv),
        "autodft_csv": _record(args.autodft_csv),
        "stage_dft_csv": _record(args.stage_dft_csv),
        "automd_csv": _record(args.automd_csv),
        "csv_output": _record(csv_path),
        "jsonl_output": _record(jsonl_path),
    }
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Wrote {len(pool)} candidate cards to {csv_path}")


if __name__ == "__main__":
    main()
