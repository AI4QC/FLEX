import os

import pandas as pd


SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)

INPUT_CSV = os.path.join(PROJECT_ROOT, "data_out", "dataset_exports", "autodft_database_clean.csv")
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "data_out", "analysis_outputs")


def is_ml_ready_complete_label(row: pd.Series) -> bool:
    charge = row.get("formal_charge")
    if pd.isna(charge) or charge != 0:
        return False
    return row.get("dataset_status") == "complete_sp_esp"


def main():
    if not os.path.exists(INPUT_CSV):
        print(f"Input dataset not found: {INPUT_CSV}")
        print("Please run step7_build_dataset.py first.")
        return

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    df = pd.read_csv(INPUT_CSV)

    ml_ready_df = df[df.apply(is_ml_ready_complete_label, axis=1)].copy()

    output_csv = os.path.join(OUTPUT_DIR, "autodft_ml_complete_sp_esp.csv")
    ml_ready_df.to_csv(output_csv, index=False)

    print(f"Saved ML-ready complete-label table to: {output_csv}")
    print(f"ML-ready complete-label count: {len(ml_ready_df)}")


if __name__ == "__main__":
    main()
