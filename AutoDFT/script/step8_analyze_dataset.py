import os

import pandas as pd


SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)

INPUT_CSV = os.path.join(PROJECT_ROOT, "data_out", "dataset_exports", "autodft_database_clean.csv")
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "data_out", "analysis_outputs")


def describe_numeric(df: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    available = [col for col in columns if col in df.columns]
    if not available:
        return pd.DataFrame()
    return df[available].describe().T


def main():
    if not os.path.exists(INPUT_CSV):
        print(f"Input dataset not found: {INPUT_CSV}")
        print("Please run step7_build_dataset.py first.")
        return

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    df = pd.read_csv(INPUT_CSV)

    summary_rows = [
        {"metric": "total_molecules", "value": len(df)},
        {"metric": "complete_sp_esp", "value": int((df["dataset_status"] == "complete_sp_esp").sum())},
        {"metric": "complete_sp_no_esp", "value": int((df["dataset_status"] == "complete_sp_no_esp").sum())},
        {"metric": "complete_opt_only", "value": int((df["dataset_status"] == "complete_opt_only").sum())},
        {"metric": "no_valid_opt", "value": int((df["dataset_status"] == "no_valid_opt").sum())},
        {"metric": "neutral_molecules", "value": int((df["formal_charge"] == 0).sum())},
        {"metric": "non_neutral_molecules", "value": int((df["formal_charge"] != 0).sum())},
    ]
    summary_df = pd.DataFrame(summary_rows)

    missing_df = pd.DataFrame({
        "column": df.columns,
        "missing_count": [int(df[col].isna().sum()) for col in df.columns],
        "missing_fraction": [float(df[col].isna().mean()) for col in df.columns],
    }).sort_values(["missing_count", "column"], ascending=[False, True])

    numeric_stats_df = describe_numeric(
        df,
        [
            "electronic_energy_opt_hartree",
            "electronic_energy_sp_hartree",
            "HOMO_eV",
            "LUMO_eV",
            "gap_eV",
            "dipole_moment_debye",
            "esp_max_kcal_mol",
            "esp_min_kcal_mol",
            "esp_variance_kcal2_mol2",
            "volume_ang3",
        ],
    )

    complete_df = df[df["dataset_status"] == "complete_sp_esp"].copy()
    neutral_complete_df = complete_df[complete_df["formal_charge"] == 0].copy()

    complete_df.to_csv(os.path.join(OUTPUT_DIR, "complete_sp_esp_dataset.csv"), index=False)
    neutral_complete_df.to_csv(os.path.join(OUTPUT_DIR, "neutral_complete_dataset.csv"), index=False)
    summary_df.to_csv(os.path.join(OUTPUT_DIR, "dataset_summary.csv"), index=False)
    missing_df.to_csv(os.path.join(OUTPUT_DIR, "missingness_summary.csv"), index=False)
    numeric_stats_df.to_csv(os.path.join(OUTPUT_DIR, "numeric_property_summary.csv"))

    md_path = os.path.join(OUTPUT_DIR, "dataset_analysis_summary.md")
    with open(md_path, "w", encoding="utf-8") as f:
        f.write("# AutoDFT Dataset Analysis Summary\n\n")
        f.write("## Overview\n\n")
        for row in summary_rows:
            f.write(f"- `{row['metric']}`: {row['value']}\n")
        f.write("\n## Notes\n\n")
        f.write("- `complete_sp_esp` is the main subset recommended for downstream analysis and modeling.\n")
        f.write("- `neutral_complete_dataset.csv` is a convenient starting point if you want to focus on neutral organic molecules.\n")
        f.write("- See `missingness_summary.csv` and `numeric_property_summary.csv` for column-level QC.\n")

    print(f"Saved dataset summary to: {os.path.join(OUTPUT_DIR, 'dataset_summary.csv')}")
    print(f"Saved missingness summary to: {os.path.join(OUTPUT_DIR, 'missingness_summary.csv')}")
    print(f"Saved numeric property summary to: {os.path.join(OUTPUT_DIR, 'numeric_property_summary.csv')}")
    print(f"Saved complete dataset subset to: {os.path.join(OUTPUT_DIR, 'complete_sp_esp_dataset.csv')}")
    print(f"Saved neutral complete subset to: {os.path.join(OUTPUT_DIR, 'neutral_complete_dataset.csv')}")
    print(f"Saved markdown summary to: {md_path}")


if __name__ == "__main__":
    main()
