"""Repair only validator-proven SMILES copy errors with an audit receipt."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from LLM_Virtual_Screening.scripts.run_prompt_sweep import portable_path, write_success_manifest
from LLM_Virtual_Screening.scripts.validate_llm_selection import TARGET_ID, load_candidate_cards, validate_selection


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def repair_selection(
    selection: dict[str, Any], cards: dict[str, dict[str, Any]]
) -> tuple[dict[str, Any], list[dict[str, str]], dict[str, Any]]:
    original_report = validate_selection(selection, cards, 12, 20, TARGET_ID)
    errors = list(original_report["errors"])
    if original_report["valid"] or not errors:
        raise ValueError("selection must have at least one validation error")
    if any(not error.startswith("SMILES mismatch for ") for error in errors):
        raise ValueError(f"refusing non-SMILES repair: {errors}")

    repaired = copy.deepcopy(selection)
    repairs: list[dict[str, str]] = []
    for candidate in repaired.get("candidates", []):
        candidate_id = str(candidate.get("candidate_id", ""))
        card = cards.get(candidate_id)
        if not card:
            continue
        expected = str(card.get("smiles", ""))
        observed = str(candidate.get("smiles", ""))
        if expected and observed != expected:
            repairs.append({"candidate_id": candidate_id, "observed_smiles": observed, "repaired_smiles": expected})
            candidate["smiles"] = expected
    if len(repairs) != len(errors):
        raise ValueError(f"repair/error count mismatch: repairs={len(repairs)} errors={len(errors)}")

    repaired_report = validate_selection(repaired, cards, 12, 20, TARGET_ID)
    if not repaired_report["valid"]:
        raise ValueError(f"repaired selection is still invalid: {repaired_report['errors']}")
    return repaired, repairs, repaired_report


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--selection", type=Path, required=True)
    parser.add_argument("--candidate-batch", type=Path, required=True)
    parser.add_argument("--output-selection", type=Path, required=True)
    parser.add_argument("--output-validation", type=Path, required=True)
    parser.add_argument("--receipt", type=Path, required=True)
    parser.add_argument("--request", type=Path, required=True)
    parser.add_argument("--raw-response", type=Path, required=True)
    parser.add_argument("--success-manifest", type=Path, required=True)
    parser.add_argument("--model-tag", default="qwen")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    selection = json.loads(args.selection.read_text(encoding="utf-8"))
    cards = load_candidate_cards(args.candidate_batch)
    repaired, repairs, repaired_report = repair_selection(selection, cards)

    for path in (args.output_selection, args.output_validation, args.receipt, args.success_manifest):
        path.parent.mkdir(parents=True, exist_ok=True)
    args.output_selection.write_text(json.dumps(repaired, indent=2, ensure_ascii=False), encoding="utf-8")
    args.output_validation.write_text(json.dumps(repaired_report, indent=2, ensure_ascii=False), encoding="utf-8")
    receipt = {
        "repair_type": "validator_proven_smiles_copy_only",
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "source_selection": portable_path(args.selection),
        "candidate_batch": portable_path(args.candidate_batch),
        "output_selection": portable_path(args.output_selection),
        "repairs": repairs,
        "unchanged_fields": "candidate IDs, ranks, scores, rationales, risks, and all non-SMILES fields",
        "sha256": {
            "source_selection": sha256(args.selection),
            "candidate_batch": sha256(args.candidate_batch),
            "output_selection": sha256(args.output_selection),
            "output_validation": sha256(args.output_validation),
        },
    }
    args.receipt.write_text(json.dumps(receipt, indent=2, ensure_ascii=False), encoding="utf-8")

    write_success_manifest(
        args.success_manifest,
        args.request,
        1,
        args.model_tag,
        args.output_selection,
        args.raw_response,
        args.output_validation.parent,
        "passed",
    )
    manifest = json.loads(args.success_manifest.read_text(encoding="utf-8"))
    manifest["selection_repair"] = {
        "type": receipt["repair_type"],
        "receipt_path": portable_path(args.receipt),
        "receipt_sha256": sha256(args.receipt),
    }
    args.success_manifest.write_text(json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({"valid": True, "repair_count": len(repairs), "repairs": repairs}, ensure_ascii=False))


if __name__ == "__main__":
    main()
