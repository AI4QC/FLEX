"""Validate and export the final LLM_RAG_V3 clean molecule library.

The repository keeps the final clean library in
``results/clean_data_result/fluorinated_electrolytes_clean.csv`` and the
matching JSONL file beside it.  This script is intentionally compact: it checks
the final table, normalizes simple list separators, and rewrites the JSONL copy.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pandas as pd
from rdkit import Chem


REQUIRED_COLUMNS = [
    "molecule_name",
    "smiles",
    "formula",
    "doi_count",
    "dois",
    "roles",
    "verified_by",
]


def default_result_dir() -> Path:
    return Path(__file__).resolve().parents[1]


def split_values(value: object) -> list[str]:
    if pd.isna(value):
        return []
    text = str(value).strip()
    if not text:
        return []
    return [item.strip() for item in text.replace("|", ";").split(";") if item.strip()]


def load_clean_table(csv_path: Path) -> pd.DataFrame:
    if not csv_path.exists():
        raise FileNotFoundError(f"Clean molecule table not found: {csv_path}")
    df = pd.read_csv(csv_path)
    missing = [col for col in REQUIRED_COLUMNS if col not in df.columns]
    if missing:
        raise ValueError(f"Missing required columns in {csv_path}: {missing}")
    return df[REQUIRED_COLUMNS].copy()


def validate_clean_table(df: pd.DataFrame, expected_rows: int | None = 822) -> pd.DataFrame:
    if expected_rows is not None and len(df) != expected_rows:
        raise ValueError(f"Expected {expected_rows} rows, found {len(df)}")

    df["molecule_name"] = df["molecule_name"].fillna("").astype(str).str.strip()
    df["smiles"] = df["smiles"].fillna("").astype(str).str.strip()
    df["formula"] = df["formula"].fillna("").astype(str).str.strip()
    df["verified_by"] = df["verified_by"].fillna("").astype(str).str.strip()
    df["doi_count"] = pd.to_numeric(df["doi_count"], errors="raise").astype(int)

    if df["molecule_name"].eq("").any():
        raise ValueError("Empty molecule_name values found")
    if df["smiles"].eq("").any():
        raise ValueError("Empty SMILES values found")
    if df["smiles"].duplicated().any():
        dupes = df.loc[df["smiles"].duplicated(), "smiles"].head(5).tolist()
        raise ValueError(f"Duplicate SMILES found: {dupes}")

    invalid_smiles: list[str] = []
    non_target_smiles: list[str] = []
    for smiles in df["smiles"]:
        mol = Chem.MolFromSmiles(smiles)
        if mol is None:
            invalid_smiles.append(smiles)
            continue
        atoms = {atom.GetSymbol() for atom in mol.GetAtoms()}
        if "C" not in atoms or "F" not in atoms:
            non_target_smiles.append(smiles)

    if invalid_smiles:
        raise ValueError(f"Invalid SMILES found: {invalid_smiles[:5]}")
    if non_target_smiles:
        raise ValueError(f"Non C/F target molecules found: {non_target_smiles[:5]}")

    doi_lists = df["dois"].apply(split_values)
    role_lists = df["roles"].apply(split_values)
    doi_mismatch = df.loc[doi_lists.apply(len) != df["doi_count"]]
    if not doi_mismatch.empty:
        examples = doi_mismatch[["molecule_name", "doi_count", "dois"]].head(5)
        raise ValueError(f"doi_count mismatch examples:\n{examples.to_string(index=False)}")
    if role_lists.apply(len).eq(0).any():
        examples = df.loc[role_lists.apply(len).eq(0), "molecule_name"].head(5).tolist()
        raise ValueError(f"Empty roles found: {examples}")

    return df


def write_outputs(df: pd.DataFrame, csv_path: Path, jsonl_path: Path) -> None:
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(csv_path, index=False)
    with jsonl_path.open("w", encoding="utf-8") as handle:
        for record in df.to_dict(orient="records"):
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def parse_args() -> argparse.Namespace:
    result_dir = default_result_dir()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--csv",
        type=Path,
        default=result_dir / "fluorinated_electrolytes_clean.csv",
        help="Input/output clean molecule CSV.",
    )
    parser.add_argument(
        "--jsonl",
        type=Path,
        default=result_dir / "fluorinated_electrolytes_clean.jsonl",
        help="Output clean molecule JSONL.",
    )
    parser.add_argument(
        "--expected-rows",
        type=int,
        default=822,
        help="Expected clean-library row count; set to 0 to disable.",
    )
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    expected_rows = None if args.expected_rows == 0 else args.expected_rows
    df = load_clean_table(args.csv)
    df = validate_clean_table(df, expected_rows=expected_rows)
    write_outputs(df, args.csv, args.jsonl)
    print(
        f"Validated {len(df)} molecules; wrote {args.csv} and {args.jsonl}."
    )


if __name__ == "__main__":
    main()
