import os

import pandas as pd


SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)

INPUT_CSV = os.path.join(PROJECT_ROOT, "data_out", "dataset_exports", "autodft_database_clean.csv")
OUTPUT_DIR = os.path.join(PROJECT_ROOT, "data_out", "analysis_outputs")


def is_neutral_organic(row: pd.Series) -> bool:
    smiles = str(row.get("SMILES", ""))
    charge = row.get("formal_charge")
    if pd.isna(charge) or charge != 0:
        return False

    excluded_tokens = [
        "[Li", "[Na", "[K", "[Mg", "[Al", "[B", "[Si",
        "[N+]", "[O-]", "[S-]",
    ]
    return not any(token in smiles for token in excluded_tokens)


def main():
    if not os.path.exists(INPUT_CSV):
        print(f"Input dataset not found: {INPUT_CSV}")
        print("Please run step7_build_dataset.py first.")
        return

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    df = pd.read_csv(INPUT_CSV)

    complete_df = df[df["dataset_status"] == "complete_sp_esp"].copy()
    neutral_complete_df = complete_df[complete_df["formal_charge"] == 0].copy()
    neutral_organic_complete_df = complete_df[complete_df.apply(is_neutral_organic, axis=1)].copy()

    complete_csv = os.path.join(OUTPUT_DIR, "seed_pool_complete_sp_esp.csv")
    neutral_csv = os.path.join(OUTPUT_DIR, "seed_pool_neutral_complete.csv")
    neutral_organic_csv = os.path.join(OUTPUT_DIR, "seed_pool_neutral_organic_complete.csv")

    complete_df.to_csv(complete_csv, index=False)
    neutral_complete_df.to_csv(neutral_csv, index=False)
    neutral_organic_complete_df.to_csv(neutral_organic_csv, index=False)

    print(f"Saved complete seed pool to: {complete_csv}")
    print(f"Saved neutral seed pool to: {neutral_csv}")
    print(f"Saved neutral organic seed pool to: {neutral_organic_csv}")
    print(f"Complete count: {len(complete_df)}")
    print(f"Neutral count: {len(neutral_complete_df)}")
    print(f"Neutral organic count: {len(neutral_organic_complete_df)}")


if __name__ == "__main__":
    main()
