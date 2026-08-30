"""Build blinded P4 molecule-review and paired P1-P4 insight pilot tables."""

from __future__ import annotations

import argparse
import hashlib
import json
import random
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
from LLM_Virtual_Screening.scripts.build_second_round_analysis import (
    MODELS,
    PROMPTS,
    load_cards,
    load_nominations,
    read_csv,
    sha256,
    write_csv,
)

MOLECULE_SCORES = [
    "structure_reasonableness", "additive_suitability", "interface_potential",
    "safety", "purchase_synthesis_feasibility", "overall_priority",
]
INSIGHT_SCORES = [
    "evidence_grounding", "candidate_specificity", "mechanistic_coherence",
    "risk_uncertainty_calibration", "experimental_actionability",
    "novelty_hypothesis_value",
]


def stable_order(values: set[str], seed: int, model: str) -> list[str]:
    return sorted(values, key=lambda value: hashlib.sha256(f"{seed}|{model}|{value}".encode()).hexdigest())


def explanation(row: dict[str, Any]) -> str:
    parts = [
        f"Mechanism: {row['main_mechanism']}",
        f"Expected benefit: {row['why_it_may_help']}",
        f"Risks and uncertainty: {row['known_risks']}",
        f"Missing evidence: {row['missing_evidence']}",
    ]
    if row.get("innovation_statement"):
        parts.extend(
            [
                f"Additional hypothesis: {row['innovation_statement']}",
                f"Hypothesis basis: {row['innovation_basis']}",
                f"Validation and risk: {row['innovation_validation_and_risk']}",
            ]
        )
    return "\n".join(parts)


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--runtime-root", type=Path, required=True)
    parser.add_argument("--analysis-dir", type=Path, default=ROOT / "LLM_Virtual_Screening/results/second_round")
    parser.add_argument("--local-map-dir", type=Path, required=True)
    parser.add_argument("--seed", type=int, default=20260826)
    parser.add_argument("--blocks-per-model", type=int, default=2)
    parser.add_argument("--identity-map", type=Path)
    args = parser.parse_args()

    runtime = args.runtime_root.resolve()
    analysis = args.analysis_dir.resolve()
    public_dir = analysis / "expert_review"
    local_dir = args.local_map_dir.resolve()
    local_dir.mkdir(parents=True, exist_ok=True)
    cards = load_cards(runtime / "LLM_Virtual_Screening/data/candidate_pool/rebuilt_20260822/candidate_cards_v004.jsonl")
    nominations = load_nominations(runtime, runtime / "LLM_Virtual_Screening/reports/formal_campaign/accepted", cards)

    # Molecule review: random labels, while the candidate map stays local.
    p4 = read_csv(public_dir / "p4_review_pool_internal.csv")
    identity_path = args.identity_map or public_dir / "p4_pubchem_identity.csv"
    identity_rows = read_csv(identity_path)
    identities = {row["smiles"]: row for row in identity_rows}
    p4_smiles = {row["smiles_canonical"] for row in p4}
    if len(identities) != len(identity_rows) or set(identities) != p4_smiles:
        raise ValueError("PubChem identity table must match the P4 review pool exactly")
    random.Random(args.seed).shuffle(p4)
    molecule_rows: list[dict[str, Any]] = []
    molecule_map: list[dict[str, Any]] = []
    for index, row in enumerate(p4, start=1):
        blind_id = f"R2_{index:03d}"
        card = cards[row["candidate_id"]]
        identity = identities.get(row["smiles_canonical"], {})
        molecule_rows.append(
            {
                "blind_id": blind_id,
                "smiles": row["smiles_canonical"],
                "cas": identity.get("cas", ""),
                "pubchem_cid": identity.get("pubchem_cid", ""),
                "pubchem_match_scope": identity.get("pubchem_match_scope", ""),
                "cas_match_status": identity.get("cas_match_status", ""),
                "formula": row["formula"],
                "electrolyte_family": row["electrolyte_family"],
                "mw": row["mw"],
                "n_heavy_atoms": card["n_heavy_atoms"],
                "n_fluorine": card["n_fluorine"],
                "n_oxygen": card["n_oxygen"],
                "n_nitrogen": card["n_nitrogen"],
                "n_sulfur": card["n_sulfur"],
                "dft_HOMO_eV": row["dft_HOMO_eV"],
                "dft_LUMO_eV": row["dft_LUMO_eV"],
                "dft_gap_eV": row["dft_gap_eV"],
                "dft_dipole_moment_debye": row["dft_dipole_moment_debye"],
                "dft_esp_min_kcal_mol": card["dft_esp_min_kcal_mol"],
                "dft_esp_max_kcal_mol": card["dft_esp_max_kcal_mol"],
                "dft_volume_ang3": card["dft_volume_ang3"],
                **{field: "" for field in MOLECULE_SCORES},
                "decision": "",
                "comments": "",
            }
        )
        molecule_map.append(
            {
                "blind_id": blind_id,
                "candidate_id": row["candidate_id"],
                "analysis_id": row["analysis_id"],
                "model_support": row["model_support"],
                "supporting_models": row["supporting_models"],
            }
        )
    molecule_path = public_dir / "p4_molecule_review.csv"
    write_csv(molecule_path, molecule_rows, list(molecule_rows[0]))
    write_csv(local_dir / "p4_blind_map.csv", molecule_map, list(molecule_map[0]))

    # Insight pilot: two score-independent matched candidates per model.
    by_key = {(model, prompt): {row["candidate_id"]: row for row in nominations[model, prompt]} for model in MODELS for prompt in PROMPTS}
    used: set[str] = set()
    pilot_rows: list[dict[str, Any]] = []
    pilot_map: list[dict[str, Any]] = []
    block_number = 0
    for model in MODELS:
        matched = set.intersection(*(set(by_key[model, prompt]) for prompt in PROMPTS))
        ordered = [candidate_id for candidate_id in stable_order(matched, args.seed, model) if candidate_id not in used]
        chosen: list[str] = []
        for candidate_id in ordered:
            if not chosen or cards[candidate_id].get("electrolyte_family") != cards[chosen[0]].get("electrolyte_family"):
                chosen.append(candidate_id)
            if len(chosen) == args.blocks_per_model:
                break
        if len(chosen) != args.blocks_per_model:
            raise ValueError(f"could not sample {args.blocks_per_model} distinct-family blocks for {model}")
        used.update(chosen)
        for candidate_id in chosen:
            block_number += 1
            block_id = f"IB{block_number:02d}"
            codes = ["A", "B", "C", "D"]
            random.Random(f"{args.seed}|{model}|{candidate_id}").shuffle(codes)
            for prompt, code in zip(PROMPTS, codes, strict=True):
                row = by_key[model, prompt][candidate_id]
                pilot_rows.append(
                    {
                        "block_id": block_id,
                        "card_code": code,
                        "smiles": row["smiles_canonical"],
                        "formula": row["formula"],
                        "electrolyte_family": row["electrolyte_family"],
                        "dft_HOMO_eV": row["dft_HOMO_eV"],
                        "dft_LUMO_eV": row["dft_LUMO_eV"],
                        "dft_gap_eV": row["dft_gap_eV"],
                        "dft_dipole_moment_debye": row["dft_dipole_moment_debye"],
                        "insight": explanation(row),
                        **{field: "" for field in INSIGHT_SCORES},
                        "comments": "",
                    }
                )
                pilot_map.append(
                    {
                        "block_id": block_id,
                        "card_code": code,
                        "candidate_id": candidate_id,
                        "analysis_id": row["analysis_id"],
                        "model": model,
                        "prompt": prompt,
                        "source_selection_sha256": row["source_selection_sha256"],
                    }
                )
    pilot_rows.sort(key=lambda row: (row["block_id"], row["card_code"]))
    pilot_path = public_dir / "insight_blind_pilot.csv"
    write_csv(pilot_path, pilot_rows, list(pilot_rows[0]))
    write_csv(local_dir / "insight_blind_map.csv", pilot_map, list(pilot_map[0]))

    artifacts = [
        {"path": molecule_path.name, "sha256": sha256(molecule_path)},
        {"path": pilot_path.name, "sha256": sha256(pilot_path)},
        {"path": identity_path.name, "sha256": sha256(identity_path)},
        {"path": "README.md", "sha256": sha256(public_dir / "README.md")},
    ]
    workbook_path = public_dir / "second_round_review_sample.xlsx"
    if workbook_path.is_file():
        artifacts.append({"path": workbook_path.name, "sha256": sha256(workbook_path)})
    html_path = public_dir / "second_round_expert_review.html"
    if html_path.is_file():
        artifacts.append({"path": html_path.name, "sha256": sha256(html_path)})
    public_manifest = {
        "schema_version": "second_round_expert_review_v1",
        "seed": args.seed,
        "p4_molecule_review_rows": len(molecule_rows),
        "insight_pilot_blocks": block_number,
        "insight_pilot_cards": len(pilot_rows),
        "artifacts": artifacts,
    }
    write_json(public_dir / "manifest.json", public_manifest)
    local_manifest = {
        "schema_version": "second_round_blind_map_v1",
        "seed": args.seed,
        "p4_blind_map_sha256": sha256(local_dir / "p4_blind_map.csv"),
        "insight_blind_map_sha256": sha256(local_dir / "insight_blind_map.csv"),
    }
    write_json(local_dir / "manifest.json", local_manifest)
    print(json.dumps(public_manifest, ensure_ascii=False))


if __name__ == "__main__":
    main()
