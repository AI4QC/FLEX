from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any, Dict, Iterable, List

import pandas as pd

from Molecular_Space_Definition.src.common.chemistry_utils import canonicalize_smiles

from .io_utils import mkdir_path, path_exists, read_csv, record_path, resolve_io_path, write_json


def _canonical_or_empty(smiles: object) -> str:
    try:
        return canonicalize_smiles(str(smiles))
    except Exception:
        return ""


def _split_roles(value: object) -> List[str]:
    if isinstance(value, list):
        return [str(item).strip() for item in value if str(item).strip()]
    if pd.isna(value):
        return []
    text = str(value).strip()
    if not text:
        return []
    if text.startswith("[") and text.endswith("]"):
        try:
            parsed = json.loads(text.replace("'", '"'))
            if isinstance(parsed, list):
                return [str(item).strip() for item in parsed if str(item).strip()]
        except Exception:
            pass
    return [item.strip() for item in text.replace(",", ";").split(";") if item.strip()]


def _resolve_original_jsonl(original_jsonl: Path) -> Path:
    path = Path(original_jsonl)
    if path_exists(path) and path.is_file():
        return path

    search_roots: List[Path] = []
    if path_exists(path) and path.is_dir():
        search_roots.append(path)
    search_roots.extend([path.parent, path.parent / "inputs"])
    if path.parent.name == "data":
        search_roots.extend([path.parent / "inputs", path.parent.parent / "data" / "inputs"])

    candidates: List[Path] = []
    for root in search_roots:
        if path_exists(root) and root.is_dir():
            candidates.extend(root.glob("*.jsonl"))
    unique_candidates = sorted({candidate.resolve() for candidate in candidates})
    if unique_candidates:
        preferred = [
            candidate
            for candidate in unique_candidates
            if "space_input" in candidate.name.lower() or "library" in candidate.name.lower()
        ]
        return (preferred or unique_candidates)[0]

    raise FileNotFoundError(
        f"Could not find original seed JSONL from {original_jsonl}. "
        "Pass the space input JSONL, for example data/inputs/final_library_822_space_input.jsonl."
    )


def _original_records(original_jsonl: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    resolved_jsonl = _resolve_original_jsonl(original_jsonl)
    with open(resolve_io_path(resolved_jsonl), "r", encoding="utf-8") as handle:
        for line in handle:
            if not line.strip():
                continue
            record = json.loads(line)
            smiles = _canonical_or_empty(record.get("smiles") or record.get("canonical_smiles_for_mapping"))
            if not smiles:
                continue
            record = dict(record)
            record["smiles"] = smiles
            record["molecule_name"] = record.get("molecule_name") or record.get("name") or ""
            record["roles"] = _split_roles(record.get("roles"))
            record["seed_source"] = record.get("seed_source") or "original_current_822"
            record["candidate_review_status"] = record.get("candidate_review_status") or "original_verified"
            rows.append(record)
    return rows


def _generated_records(selected_csvs: Iterable[Path], stage_label: str) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for selected_csv in selected_csvs:
        selected = read_csv(selected_csv)
        if selected.empty:
            continue
        required = {"smiles_canonical", "rule_pass", "pubchem_status"}
        missing = required - set(selected.columns)
        if missing:
            raise ValueError(f"{selected_csv} lacks required columns: {sorted(missing)}")
        selected = selected[
            selected["rule_pass"].astype(str).str.lower().isin({"true", "1"})
            & (selected["pubchem_status"].astype(str) == "found")
        ].copy()
        for idx, row in enumerate(selected.to_dict(orient="records"), start=1):
            smiles = _canonical_or_empty(row.get("smiles_canonical"))
            if not smiles:
                continue
            cid_text = str(row.get("pubchem_cids", "") or "").split(";")[0].strip()
            rows.append(
                {
                    "library_id": f"{stage_label}_GEN_{len(rows) + 1:06d}",
                    "molecule_name": f"{stage_label} generated {idx:06d}",
                    "smiles": smiles,
                    "formula": row.get("formula_rdkit", ""),
                    "pubchem_cid": cid_text,
                    "inchi_key": "",
                    "doi_count": 0,
                    "dois": "",
                    "roles": _split_roles(row.get("seed_family") or row.get("electrolyte_family") or "generated"),
                    "verified_by": "PubChem",
                    "seed_source": stage_label,
                    "candidate_review_status": "generated_pubchem_found",
                    "source_tables": record_path(selected_csv),
                    "raw_names": "",
                    "standardizer_sources": "Molecular_Space_Generation",
                    "evidence_count": 1,
                    "curation_reason": "stage_selected_pubchem_found",
                    "review_flags": "",
                    "final_library_status": "final_keep_generated_selected",
                    "final_qc_reason": "pubchem_found_and_generation_filters_passed",
                    "duplicate_group_key": f"smiles:{smiles}",
                    "merged_row_count": 1,
                    "downstream_run_tag": stage_label,
                    "canonical_smiles_for_mapping": smiles,
                    "compute_id": row.get("candidate_id", ""),
                    "compute_source": "molecular_space_generation",
                    "old_autodft_id": "",
                }
            )
    return rows


def build_expanded_space_input(
    *,
    original_jsonl: Path,
    selected_csvs: Iterable[Path],
    output_jsonl: Path,
    output_csv: Path,
    stage_label: str,
) -> List[Dict[str, Any]]:
    resolved_original_jsonl = _resolve_original_jsonl(original_jsonl)
    merged = _original_records(resolved_original_jsonl) + _generated_records(selected_csvs, stage_label)
    seen: set[str] = set()
    unique_rows: List[Dict[str, Any]] = []
    for record in merged:
        smiles = _canonical_or_empty(record.get("smiles"))
        if not smiles or smiles in seen:
            continue
        seen.add(smiles)
        record = dict(record)
        record["smiles"] = smiles
        record["canonical_smiles_for_mapping"] = smiles
        record["roles"] = _split_roles(record.get("roles"))
        unique_rows.append(record)

    mkdir_path(output_jsonl.parent)
    with open(resolve_io_path(output_jsonl), "w", encoding="utf-8") as handle:
        for record in unique_rows:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    mkdir_path(output_csv.parent)
    csv_rows = [dict(record, roles=";".join(_split_roles(record.get("roles")))) for record in unique_rows]
    pd.DataFrame(csv_rows).to_csv(resolve_io_path(output_csv), index=False)
    write_json(
        {
            "stage_label": stage_label,
            "original_jsonl": record_path(resolved_original_jsonl),
            "selected_csvs": [record_path(path) for path in selected_csvs],
            "output_jsonl": record_path(output_jsonl),
            "output_csv": record_path(output_csv),
            "unique_records": len(unique_rows),
        },
        output_jsonl.with_suffix(".manifest.json"),
    )
    return unique_rows


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Build JSONL input for recomputing an expanded molecular space.")
    parser.add_argument("--original-jsonl", required=True)
    parser.add_argument("--selected-csv", action="append", required=True)
    parser.add_argument("--output-jsonl", required=True)
    parser.add_argument("--output-csv", required=True)
    parser.add_argument("--stage-label", required=True)
    return parser


def main() -> None:
    args = build_arg_parser().parse_args()
    rows = build_expanded_space_input(
        original_jsonl=Path(args.original_jsonl).resolve(),
        selected_csvs=[Path(value).resolve() for value in args.selected_csv],
        output_jsonl=Path(args.output_jsonl).resolve(),
        output_csv=Path(args.output_csv).resolve(),
        stage_label=str(args.stage_label),
    )
    print(json.dumps({"rows": len(rows), "output_jsonl": record_path(Path(args.output_jsonl))}, ensure_ascii=False))


if __name__ == "__main__":
    main()
