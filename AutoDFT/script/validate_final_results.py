"""Validate final AutoDFT and AutoMD result tables.

This lightweight check is intended for repository QA after result refreshes. It
does not submit jobs or parse raw HPC logs.
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd


PROJECT_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = PROJECT_ROOT.parent
AUTOMD_ROOT = REPO_ROOT / "AutoMD"

DFT_EXPORTS = {
    "autodft_database_clean": PROJECT_ROOT / "data_out/dataset_exports/autodft_database_clean.csv",
}
DFT_ANALYSIS = {
    "dataset_summary": PROJECT_ROOT / "data_out/analysis_outputs/dataset_summary.csv",
    "missingness_summary": PROJECT_ROOT / "data_out/analysis_outputs/missingness_summary.csv",
    "numeric_property_summary": PROJECT_ROOT / "data_out/analysis_outputs/numeric_property_summary.csv",
    "autodft_ml_complete_sp_esp": PROJECT_ROOT / "data_out/analysis_outputs/autodft_ml_complete_sp_esp.csv",
}
AUTOMD_MASTER = AUTOMD_ROOT / "output/Master_Results.csv"

REQUIRED_DFT_COLUMNS = [
    "molecule_id",
    "name",
    "SMILES",
    "dataset_status",
    "HOMO_eV",
    "LUMO_eV",
    "gap_eV",
    "esp_min_kcal_mol",
    "volume_ang3",
    "final_dataset_id",
]
REQUIRED_MD_COLUMNS = [
    "Molecule",
    "Density_Mean",
    "Potential_Mean",
    "Enthalpy_Mean",
    "Temperature_Mean",
    "Volume_Mean",
    "final_dataset_id",
]


def require_file(path: Path) -> None:
    if not path.exists():
        raise FileNotFoundError(path)


def check_columns(df: pd.DataFrame, required: list[str], label: str) -> None:
    missing = [col for col in required if col not in df.columns]
    if missing:
        raise ValueError(f"{label} missing columns: {missing}")


def expected_ids(n: int) -> list[str]:
    return [f"mol_{i:04d}" for i in range(1, n + 1)]


def validate_table_822(path: Path, id_col: str, label: str, expected_rows: int) -> pd.DataFrame:
    require_file(path)
    df = pd.read_csv(path)
    if len(df) != expected_rows:
        raise ValueError(f"{label} expected {expected_rows} rows, found {len(df)}")
    ids = df[id_col].astype(str).tolist()
    if ids != expected_ids(expected_rows):
        raise ValueError(f"{label} {id_col} is not sequential mol_0001...mol_{expected_rows:04d}")
    return df


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--expected-rows", type=int, default=822)
    args = parser.parse_args()

    for label, path in DFT_EXPORTS.items():
        df = validate_table_822(path, "molecule_id", label, args.expected_rows)
        if label == "autodft_database_clean":
            check_columns(df, REQUIRED_DFT_COLUMNS, label)

    clean_df = pd.read_csv(DFT_EXPORTS["autodft_database_clean"])
    status_counts = clean_df["dataset_status"].value_counts(dropna=False).to_dict()
    if status_counts.get("complete_sp_esp", 0) <= 0:
        raise ValueError("No complete_sp_esp rows found in AutoDFT clean database")
    if "seed_smiles" in clean_df.columns:
        if not clean_df["SMILES"].astype(str).equals(clean_df["seed_smiles"].astype(str)):
            raise ValueError("AutoDFT SMILES does not match final seed_smiles for every row")

    if "source_selected" in clean_df.columns:
        rescue_df = clean_df[clean_df["source_selected"].eq("rescue")]
        if rescue_df.empty:
            raise ValueError("Expected rescue rows are missing from AutoDFT final database")

    for label, path in DFT_ANALYSIS.items():
        require_file(path)
        df = pd.read_csv(path)
        if label == "autodft_ml_complete_sp_esp":
            expected_complete = int((clean_df["dataset_status"] == "complete_sp_esp").sum())
            if len(df) != expected_complete:
                raise ValueError(
                    f"{label} expected {expected_complete} rows from dataset_status, found {len(df)}"
                )
            if not (df["formal_charge"] == 0).all():
                raise ValueError(f"{label} contains non-neutral molecules")

    md_df = validate_table_822(AUTOMD_MASTER, "Molecule", "AutoMD Master_Results", args.expected_rows)
    check_columns(md_df, REQUIRED_MD_COLUMNS, "AutoMD Master_Results")
    if md_df["final_dataset_id"].astype(str).tolist() != expected_ids(args.expected_rows):
        raise ValueError("AutoMD final_dataset_id is not sequential mol_0001...mol_0822")

    print("AutoDFT/AutoMD final result validation passed.")
    print(f"AutoDFT dataset_status counts: {status_counts}")
    print(f"AutoMD rows: {len(md_df)}")


if __name__ == "__main__":
    main()
