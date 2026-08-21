"""Build model-facing batches while hiding private provenance and MD fields."""

from __future__ import annotations

import argparse
import json
import math
import re
from pathlib import Path
from typing import Any

import pandas as pd


ROOT = Path(__file__).resolve().parents[2]
DEFAULT_POOL = ROOT / "LLM_Virtual_Screening/data/candidate_pool/candidate_cards_v004.csv"
DEFAULT_OUTPUT_DIR = ROOT / "LLM_Virtual_Screening/data/prompt_batches"
TARGET_ID = "long_life_li_metal_battery_additive"
DEFAULT_BATCH_ID = "li50"


def clean_value(value: Any) -> Any:
    if value is None or (isinstance(value, float) and math.isnan(value)) or pd.isna(value):
        return None
    return value.item() if hasattr(value, "item") else value


def row_number(analysis_id: Any) -> int | None:
    match = re.search(r"(\d+)$", str(analysis_id))
    return int(match.group(1)) if match else None


def infer_origin(analysis_id: Any, seed_count: int) -> str:
    number = row_number(analysis_id)
    return "seed_822" if number is not None and number <= seed_count else "stage_generated"


def add_sampling_features(df: pd.DataFrame, seed_count: int) -> pd.DataFrame:
    out = df.copy()
    out["origin"] = out["analysis_id"].map(lambda value: infer_origin(value, seed_count))
    out["dft_status"] = out.get("dft_dataset_status", pd.Series(index=out.index)).fillna("missing")
    out["has_complete_dft"] = out["dft_status"].eq("complete_sp_esp")
    return out


def select_stage_dft_full_rows(
    df: pd.DataFrame, batch_size: int, random_seed: int
) -> tuple[pd.DataFrame, dict[str, list[str]]]:
    complete_stage = df[
        df["origin"].eq("stage_generated")
        & df["dft_status"].eq("complete_sp_esp")
        & df.get("dft_source", pd.Series("", index=df.index))
        .fillna("")
        .astype(str)
        .str.contains("stage", case=False)
    ].copy()
    if complete_stage.empty:
        complete_stage = df[
            df["origin"].eq("stage_generated")
            & df["dft_status"].eq("complete_sp_esp")
        ].copy()
    if complete_stage.empty:
        raise ValueError("no generated complete_sp_esp DFT rows available")

    if batch_size <= 0 or batch_size >= len(complete_stage):
        batch = complete_stage.copy()
    else:
        batch = complete_stage.sample(n=batch_size, random_state=random_seed).copy()
    batch = batch.sort_values(["analysis_id", "candidate_id"], kind="mergesort").reset_index(drop=True)
    batch["batch_order"] = range(len(batch))
    batch["sampling_reason"] = "stage_generated_complete_dft_full_pass"
    reasons = {
        str(candidate_id): ["stage_generated_complete_dft_full_pass"]
        for candidate_id in batch["candidate_id"]
    }
    return batch, reasons


def compact_card(row: pd.Series) -> dict[str, Any]:
    dft = {
        "status": clean_value(row.get("dft_status")),
        "HOMO_eV": clean_value(row.get("dft_HOMO_eV")),
        "LUMO_eV": clean_value(row.get("dft_LUMO_eV")),
        "gap_eV": clean_value(row.get("dft_gap_eV")),
        "dipole_moment_debye": clean_value(row.get("dft_dipole_moment_debye")),
        "esp_max_kcal_mol": clean_value(row.get("dft_esp_max_kcal_mol")),
        "esp_min_kcal_mol": clean_value(row.get("dft_esp_min_kcal_mol")),
        "esp_variance_kcal2_mol2": clean_value(row.get("dft_esp_variance_kcal2_mol2")),
    }
    missing_evidence: list[str] = []
    if dft["status"] == "missing":
        missing_evidence.append("expanded-stage DFT label not available in this snapshot")
    elif dft["status"] != "complete_sp_esp":
        missing_evidence.append(f"DFT status is {dft['status']}, not complete_sp_esp")
    return {
        "candidate_id": clean_value(row.get("candidate_id")),
        "smiles": clean_value(row.get("smiles_canonical")),
        "formula": clean_value(row.get("formula")),
        "structural_family": clean_value(row.get("electrolyte_family")),
        "basic_descriptors": {
            "mw": clean_value(row.get("mw")),
            "n_heavy_atoms": clean_value(row.get("n_heavy_atoms")),
            "formal_charge": clean_value(row.get("formal_charge")),
            "n_fluorine": clean_value(row.get("n_fluorine")),
            "n_oxygen": clean_value(row.get("n_oxygen")),
            "n_nitrogen": clean_value(row.get("n_nitrogen")),
            "n_sulfur": clean_value(row.get("n_sulfur")),
        },
        "space_context": {
            "cluster_label": clean_value(row.get("cluster_label")),
            "cluster_confidence": clean_value(row.get("cluster_confidence")),
        },
        "dft": dft,
        "missing_evidence": missing_evidence,
    }


def write_jsonl(records: list[dict[str, Any]], path: Path) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for record in records:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--candidate-pool-csv", type=Path, default=DEFAULT_POOL)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--batch-id", default=DEFAULT_BATCH_ID)
    parser.add_argument("--batch-size", type=int, default=0, help="0 keeps every eligible row")
    parser.add_argument("--seed-count", type=int, default=822)
    parser.add_argument("--random-seed", type=int, default=20260615)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    if not args.candidate_pool_csv.exists():
        raise FileNotFoundError(args.candidate_pool_csv)
    df = pd.read_csv(args.candidate_pool_csv, low_memory=False)
    required = {"candidate_id", "analysis_id", "smiles_canonical", "electrolyte_family", "cluster_label"}
    missing = sorted(required - set(df.columns))
    if missing:
        raise ValueError(f"candidate pool missing columns: {missing}")

    featured = add_sampling_features(df, args.seed_count)
    batch, _ = select_stage_dft_full_rows(featured, args.batch_size, args.random_seed)
    cards = [compact_card(row) for _, row in batch.iterrows()]

    args.output_dir.mkdir(parents=True, exist_ok=True)
    csv_path = args.output_dir / f"{args.batch_id}.csv"
    jsonl_path = args.output_dir / f"{args.batch_id}.jsonl"
    manifest_path = args.output_dir / f"{args.batch_id}_manifest.json"
    batch.to_csv(csv_path, index=False)
    write_jsonl(cards, jsonl_path)
    manifest = {
        "batch_id": args.batch_id,
        "target_id": TARGET_ID,
        "batch_size": int(len(batch)),
        "mode": "stage_dft_full",
        "random_seed": args.random_seed,
        "source_candidate_pool": str(args.candidate_pool_csv),
        "csv_output": str(csv_path),
        "jsonl_output": str(jsonl_path),
        "eligibility": {"origin": "stage_generated", "dft_status": "complete_sp_esp"},
        "llm_hidden_fields": [
            "roles", "origin", "analysis_id", "sampling_reason", "internal_priority_score",
            "dft_source", "dft_stage", "dft_generated_pool_index", "all_md_fields",
        ],
        "origin_counts": batch["origin"].value_counts(dropna=False).to_dict(),
        "dft_status_counts": batch["dft_status"].value_counts(dropna=False).to_dict(),
        "family_counts": batch["electrolyte_family"].fillna("missing").value_counts().to_dict(),
        "cluster_count": int(batch["cluster_label"].nunique(dropna=True)),
    }
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"Wrote {len(batch)} model-facing cards to {jsonl_path}")


if __name__ == "__main__":
    main()
