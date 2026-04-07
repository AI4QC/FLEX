import os
from typing import Optional

import pandas as pd

from dft_result_utils import parse_multiwfn_csv, parse_step2_summary


SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)

STEP1_CSV = os.path.join(PROJECT_ROOT, "data_out", "step1_structure_validation", "step1_valid_molecules.csv")
STEP2_SUMMARY_CSV = os.path.join(PROJECT_ROOT, "data_out", "step2_conformers", "step2_summary.csv")
STEP6_GAUSSIAN_CSV = os.path.join(PROJECT_ROOT, "data_out", "step6_parsed_results", "step6_gaussian_results_merged.csv")
STEP5_MULTIWFN_CSV = os.path.join(PROJECT_ROOT, "data_out", "step5_wavefunction", "step5_esp_results.csv")

OUTPUT_DIR = os.path.join(PROJECT_ROOT, "data_out", "dataset_exports")


def build_base_table() -> pd.DataFrame:
    if not os.path.exists(STEP1_CSV):
        return pd.DataFrame()

    df = pd.read_csv(STEP1_CSV)
    rename_map = {
        "ID": "molecule_id",
        "Name": "name",
        "Original_SMILES": "smiles_original",
        "Canonical_SMILES": "SMILES",
        "Charge": "formal_charge",
        "XYZ_File": "initial_xyz_file",
    }
    return df.rename(columns=rename_map)


def coalesce_columns(df: pd.DataFrame, target: str, candidates: list[str]) -> pd.DataFrame:
    series: Optional[pd.Series] = None
    for col in candidates:
        if col not in df.columns:
            continue
        if series is None:
            series = df[col]
        else:
            series = series.combine_first(df[col])

    if series is not None:
        df[target] = series

    drop_cols = [col for col in candidates if col in df.columns and col != target]
    if drop_cols:
        df = df.drop(columns=drop_cols, errors="ignore")
    return df


def normalize_numeric_columns(df: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    for col in columns:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def derive_status(row: pd.Series) -> str:
    if pd.notna(row.get("electronic_energy_sp_hartree")) and pd.notna(row.get("esp_max_kcal_mol")):
        return "complete_sp_esp"
    if pd.notna(row.get("electronic_energy_sp_hartree")):
        return "complete_sp_no_esp"
    if pd.notna(row.get("electronic_energy_opt_hartree")):
        return "complete_opt_only"
    return "no_valid_opt"


def reorder_columns(df: pd.DataFrame) -> pd.DataFrame:
    preferred_order = [
        "molecule_id",
        "name",
        "SMILES",
        "smiles_original",
        "formal_charge",
        "multiplicity",
        "dataset_status",
        "Formula_Original",
        "Formula_RDKit",
        "Formula_Match",
        "Status",
        "step2_status",
        "step2_time_s",
        "opt_level_of_theory",
        "sp_level_of_theory",
        "opt_converged",
        "sp_converged",
        "imag_freq_count",
        "optimized_xyz_path",
        "initial_xyz_file",
        "opt_log_path",
        "opt_gjf_path",
        "sp_log_path",
        "sp_gjf_path",
        "multiwfn_log_path",
        "electronic_energy_opt_hartree",
        "electronic_energy_opt_eV",
        "electronic_energy_sp_hartree",
        "electronic_energy_sp_eV",
        "HOMO_hartree",
        "LUMO_hartree",
        "gap_hartree",
        "HOMO_eV",
        "LUMO_eV",
        "gap_eV",
        "dipole_moment_debye",
        "ZPVE_hartree",
        "U0_hartree",
        "U298_hartree",
        "H298_hartree",
        "G298_hartree",
        "Cv_cal_mol_K",
        "esp_max_kcal_mol",
        "esp_min_kcal_mol",
        "esp_variance_kcal2_mol2",
        "volume_ang3",
    ]
    existing = [col for col in preferred_order if col in df.columns]
    remaining = [col for col in df.columns if col not in existing]
    return df[existing + remaining]


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    base_df = build_base_table()
    gaussian_df = pd.read_csv(STEP6_GAUSSIAN_CSV) if os.path.exists(STEP6_GAUSSIAN_CSV) else pd.DataFrame()

    multiwfn_map = parse_multiwfn_csv(STEP5_MULTIWFN_CSV)
    multiwfn_df = pd.DataFrame(multiwfn_map.values()) if multiwfn_map else pd.DataFrame()

    step2_map = parse_step2_summary(STEP2_SUMMARY_CSV)
    step2_df = pd.DataFrame(step2_map.values()) if step2_map else pd.DataFrame()
    if not step2_df.empty:
        step2_df = step2_df.rename(columns={"ID": "molecule_id", "Status": "step2_status", "Time_s": "step2_time_s"})

    merged_df = base_df.copy()
    if not step2_df.empty:
        merged_df = merged_df.merge(step2_df, on="molecule_id", how="left")
    if not gaussian_df.empty:
        merged_df = merged_df.merge(gaussian_df, on="molecule_id", how="left")
    if not multiwfn_df.empty:
        merged_df = merged_df.merge(multiwfn_df, on="molecule_id", how="left")

    merged_df = coalesce_columns(
        merged_df,
        target="formal_charge",
        candidates=["formal_charge", "formal_charge_x", "formal_charge_y", "sp_formal_charge"],
    )
    merged_df = coalesce_columns(
        merged_df,
        target="multiplicity",
        candidates=["multiplicity", "sp_multiplicity"],
    )

    merged_df = normalize_numeric_columns(
        merged_df,
        [
            "formal_charge",
            "multiplicity",
            "imag_freq_count",
            "step2_time_s",
            "electronic_energy_opt_hartree",
            "electronic_energy_opt_eV",
            "electronic_energy_sp_hartree",
            "electronic_energy_sp_eV",
            "HOMO_hartree",
            "LUMO_hartree",
            "gap_hartree",
            "HOMO_eV",
            "LUMO_eV",
            "gap_eV",
            "dipole_moment_debye",
            "ZPVE_hartree",
            "U0_hartree",
            "U298_hartree",
            "H298_hartree",
            "G298_hartree",
            "Cv_cal_mol_K",
            "esp_max_kcal_mol",
            "esp_min_kcal_mol",
            "esp_variance_kcal2_mol2",
            "volume_ang3",
        ],
    )

    for col in ["formal_charge", "multiplicity", "imag_freq_count"]:
        if col in merged_df.columns:
            merged_df[col] = merged_df[col].astype("Int64")

    merged_df["dataset_status"] = merged_df.apply(derive_status, axis=1)
    merged_df = reorder_columns(merged_df)

    metadata_columns = [
        "molecule_id",
        "name",
        "SMILES",
        "smiles_original",
        "formal_charge",
        "multiplicity",
        "dataset_status",
        "Formula_Original",
        "Formula_RDKit",
        "Formula_Match",
        "Status",
        "step2_status",
        "step2_time_s",
        "opt_level_of_theory",
        "sp_level_of_theory",
        "opt_converged",
        "sp_converged",
        "imag_freq_count",
        "optimized_xyz_path",
        "initial_xyz_file",
        "opt_log_path",
        "opt_gjf_path",
        "sp_log_path",
        "sp_gjf_path",
        "multiwfn_log_path",
    ]
    property_columns = [
        "molecule_id",
        "electronic_energy_opt_hartree",
        "electronic_energy_opt_eV",
        "electronic_energy_sp_hartree",
        "electronic_energy_sp_eV",
        "HOMO_hartree",
        "LUMO_hartree",
        "gap_hartree",
        "HOMO_eV",
        "LUMO_eV",
        "gap_eV",
        "dipole_moment_debye",
        "ZPVE_hartree",
        "U0_hartree",
        "U298_hartree",
        "H298_hartree",
        "G298_hartree",
        "Cv_cal_mol_K",
        "esp_max_kcal_mol",
        "esp_min_kcal_mol",
        "esp_variance_kcal2_mol2",
        "volume_ang3",
    ]

    metadata_df = merged_df[[col for col in metadata_columns if col in merged_df.columns]].copy()
    properties_df = merged_df[[col for col in property_columns if col in merged_df.columns]].copy()

    full_csv = os.path.join(OUTPUT_DIR, "autodft_database_full.csv")
    clean_csv = os.path.join(OUTPUT_DIR, "autodft_database_clean.csv")
    metadata_csv = os.path.join(OUTPUT_DIR, "autodft_metadata.csv")
    properties_csv = os.path.join(OUTPUT_DIR, "autodft_properties.csv")

    merged_df.to_csv(full_csv, index=False)
    merged_df.to_csv(clean_csv, index=False)
    metadata_df.to_csv(metadata_csv, index=False)
    properties_df.to_csv(properties_csv, index=False)

    print(f"Saved full dataset to: {full_csv}")
    print(f"Saved clean dataset to: {clean_csv}")
    print(f"Saved metadata table to: {metadata_csv}")
    print(f"Saved properties table to: {properties_csv}")


if __name__ == "__main__":
    main()
