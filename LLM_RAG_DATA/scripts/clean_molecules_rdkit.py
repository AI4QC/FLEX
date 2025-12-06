"""
RDKit-based cleaning and feature computation for literature-mined molecules.

This script reads the full literature test set produced by LLM_RAG_V2:
    LLM_RAG_DATA/data/literature_testset_molecules_full.jsonl

It then:
1. filters out entries without SMILES, obvious polymers/gels and salt-like species;
2. validates SMILES with RDKit and keeps only organic fluorinated molecules;
3. computes basic structural features (F/C/O counts, F/C and F/O ratios,
   and simple fluorination pattern descriptors);
4. de-duplicates molecules using InChIKey when available (fallback: SMILES);
5. aggregates paper DOIs per unique molecule.

Outputs:
    LLM_RAG_DATA/data_clean/molecules_clean.parquet
    LLM_RAG_DATA/data_clean/molecules_clean.jsonl
"""

import json
import os
from pathlib import Path
from typing import List, Optional

import pandas as pd
from rdkit import Chem
from rdkit.Chem import rdMolDescriptors


ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = ROOT / "LLM_RAG_DATA" / "data"
OUT_DIR = ROOT / "LLM_RAG_DATA" / "data_clean"


def load_molecules(path: Path) -> pd.DataFrame:
    """
    Load literature_testset_molecules_full.jsonl into a DataFrame.
    """
    records: List[dict] = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            records.append(json.loads(line))
    return pd.DataFrame(records)


def basic_filter(df: pd.DataFrame) -> pd.DataFrame:
    """
    Apply simple string-based filters before RDKit parsing.

    - drop rows without SMILES;
    - drop obvious polymers/quasi-solids/gels/membranes;
    - drop salt-like species (LiPF6, LiFSI, etc.).
    """
    df = df.copy()

    # must have non-empty SMILES
    df = df[df["smiles"].notna()]
    df = df[df["smiles"].astype(str).str.len() > 0]

    def is_macro_or_poly(name: str) -> bool:
        lname = name.lower()
        bad_keywords = [
            "polymer",
            "quasi-solid",
            "quasi solid",
            "gel",
            "membrane",
            "separator",
        ]
        return any(k in lname for k in bad_keywords)

    def is_salt_like(name: str) -> bool:
        lname = name.lower().replace(" ", "")
        salt_patterns = [
            "lipf6",
            "lifsi",
            "litfsi",
            "liafs",
            "napf6",
            "nafs",
            "nafsi",
        ]
        return any(p in lname for p in salt_patterns)

    # build helper columns
    full = df["molecule_name_full"].fillna("").astype(str)
    raw = df["molecule_name_raw"].fillna("").astype(str)
    name_all = full + " " + raw

    mask_macro = name_all.apply(is_macro_or_poly)
    mask_salt = name_all.apply(is_salt_like)

    df = df[~mask_macro & ~mask_salt].copy()
    return df


def compute_features(df: pd.DataFrame) -> pd.DataFrame:
    """
    Use RDKit to validate SMILES, compute InChIKey (if available)
    and simple F/C/O features plus fluorination pattern descriptors.

    Rows with invalid SMILES are dropped. Only fluorinated organic
    molecules are kept (must contain C and F, and no metal cations
    such as Li/Na/K/Mg/Ca). Molecules without InChIKey are kept and
    will later be de-duplicated by SMILES instead.
    """
    rows: List[dict] = []
    metal_atoms = {
        "Li",
        "Na",
        "K",
        "Rb",
        "Cs",
        "Mg",
        "Ca",
        "Al",
        "Zn",
    }

    for _, row in df.iterrows():
        smi = str(row["smiles"])
        mol = Chem.MolFromSmiles(smi)
        if mol is None:
            # skip molecules that RDKit cannot parse
            continue

        # atom counts
        symbols = [a.GetSymbol() for a in mol.GetAtoms()]
        f_count = sum(1 for s in symbols if s == "F")
        c_count = sum(1 for s in symbols if s == "C")
        o_count = sum(1 for s in symbols if s == "O")
        has_metal = any(s in metal_atoms for s in symbols)

        # keep only fluorinated organic molecules without metal cations
        if f_count == 0:
            continue
        if c_count == 0:
            continue
        if has_metal:
            continue

        # InChIKey (optional, depends on RDKit build)
        try:
            inchi_key: Optional[str] = rdMolDescriptors.CalcInchiKey(mol)
        except Exception:
            inchi_key = None

        # fluorinated carbon sites (CF / CF2 / CF3)
        fluorinated_carbons: List[int] = []
        for atom in mol.GetAtoms():
            if atom.GetSymbol() != "C":
                continue
            f_nei = sum(1 for n in atom.GetNeighbors() if n.GetSymbol() == "F")
            if f_nei > 0:
                fluorinated_carbons.append(f_nei)

        n_fluorinated_carbons = len(fluorinated_carbons)
        n_CF = sum(1 for n in fluorinated_carbons if n == 1)
        n_CF2 = sum(1 for n in fluorinated_carbons if n == 2)
        n_CF3 = sum(1 for n in fluorinated_carbons if n >= 3)

        out = row.to_dict()
        out["inchi_key"] = inchi_key
        out["n_F"] = f_count
        out["n_C"] = c_count
        out["n_O"] = o_count
        out["F_C_ratio"] = f_count / c_count if c_count > 0 else None
        out["F_O_ratio"] = f_count / o_count if o_count > 0 else None
        out["n_fluorinated_carbons"] = n_fluorinated_carbons
        out["n_CF"] = n_CF
        out["n_CF2"] = n_CF2
        out["n_CF3"] = n_CF3

        rows.append(out)

    if not rows:
        return pd.DataFrame()

    return pd.DataFrame(rows)


def deduplicate(df: pd.DataFrame) -> pd.DataFrame:
    """
    Deduplicate molecules by InChIKey (fallback: SMILES).

    For each unique molecule, aggregate the list of paper DOIs where it appears.
    """
    df = df.copy()
    df["molecule_id"] = df["inchi_key"]
    df.loc[df["molecule_id"].isna(), "molecule_id"] = df["smiles"]

    def agg_group(group: pd.DataFrame) -> pd.Series:
        first = group.iloc[0].copy()
        dois = sorted(set(group["paper_doi"].dropna().astype(str)))
        first["paper_dois"] = ";".join(dois)
        return first

    grouped = df.groupby("molecule_id", as_index=False).apply(agg_group)
    # groupby with apply produces an index; reset it
    grouped.reset_index(drop=True, inplace=True)
    return grouped


def save_outputs(df: pd.DataFrame, out_dir: Path) -> None:
    """
    Save cleaned molecules to Parquet and JSONL.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    jsonl_path = out_dir / "molecules_clean.jsonl"
    parquet_path = out_dir / "molecules_clean.parquet"

    # Parquet export (optional: requires pyarrow or fastparquet)
    try:
        df.to_parquet(parquet_path, index=False)
    except ImportError as exc:
        print(
            f"[WARN] Skipping Parquet export because no parquet engine is "
            f"installed (pyarrow/fastparquet). Error: {exc}"
        )

    with jsonl_path.open("w", encoding="utf-8") as f:
        for _, row in df.iterrows():
            f.write(json.dumps(row.to_dict(), ensure_ascii=False) + "\n")


def main() -> None:
    source = DATA_DIR / "literature_testset_molecules_full.jsonl"
    if not source.exists():
        raise FileNotFoundError(f"Source file not found: {source}")

    print(f"[INFO] Loading molecules from {source}")
    df = load_molecules(source)
    print(f"[INFO] Loaded {len(df)} raw records")

    df = basic_filter(df)
    print(f"[INFO] After basic filters: {len(df)} records")

    df = compute_features(df)
    print(f"[INFO] After RDKit validation: {len(df)} records")

    if df.empty:
        print("[INFO] No valid molecules remain after RDKit validation; nothing to save.")
        return

    df = deduplicate(df)
    print(f"[INFO] After de-duplication: {len(df)} unique molecules")

    if df.empty:
        print("[INFO] No unique molecules to save after de-duplication.")
        return

    save_outputs(df, OUT_DIR)
    print(f"[INFO] Saved cleaned molecules to {OUT_DIR}")


if __name__ == "__main__":
    main()
