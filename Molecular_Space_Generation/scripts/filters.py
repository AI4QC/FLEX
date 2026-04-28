from __future__ import annotations

import re
from typing import Any, Dict, List, Set

import pandas as pd
from rdkit import Chem

from Molecular_Space_Definition.scripts.common.chemistry_utils import (
    canonicalize_smiles,
    classify_electrolyte_family,
    molecule_element_set,
    validate_neutral_single_component_smiles,
)

from .config import GenerationConfig
from .io_utils import write_csv
from .progress import ProgressBar
from .pubchem_validator import PubChemValidator


REACTIVE_SMARTS = [
    "[N-]=[N+]=N",
    "OO",
    "C(=O)Cl",
]

SHORTHAND_PATTERNS = [
    re.compile(pattern, flags=re.IGNORECASE)
    for pattern in [
        r"CF3",
        r"CF2H",
        r"\bEt\b",
        r"\bPh\b",
        r"SiMe3",
        r"FCH2",
        r"F2C",
        r"CH\(",
        r"C\(F\)\(F\)H",
    ]
]


def _seed_descriptor_bounds(seed_df: pd.DataFrame) -> Dict[str, Dict[str, float]]:
    bounds: Dict[str, Dict[str, float]] = {}
    for strategy in {"A", "B", "C"}:
        subset = seed_df
        bounds[strategy] = {
            "mw_min": float(subset["mw"].quantile(0.05)),
            "mw_max": float(subset["mw"].quantile(0.95) * (1.15 if strategy == "C" else 1.05)),
            "heavy_min": float(subset["n_heavy_atoms"].quantile(0.05)),
            "heavy_max": float(subset["n_heavy_atoms"].quantile(0.95) + (4 if strategy == "C" else 2)),
        }
    return bounds


def _has_reactive_pattern(smiles: str) -> bool:
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return True
    for smarts in REACTIVE_SMARTS:
        patt = Chem.MolFromSmarts(smarts)
        if patt is not None and mol.HasSubstructMatch(patt):
            return True
    return False


def _has_shorthand_notation(text: str) -> bool:
    if not text:
        return False
    return any(pattern.search(text) is not None for pattern in SHORTHAND_PATTERNS)


def filter_candidates(raw_records: List[Dict[str, Any]], seed_df: pd.DataFrame, config: GenerationConfig) -> pd.DataFrame:
    descriptor_bounds = _seed_descriptor_bounds(seed_df)
    pubchem_validator = PubChemValidator(config)
    seed_canonical: Set[str] = set(seed_df["smiles_canonical"].dropna().astype(str))
    seed_element_union: Set[str] = set()
    for smiles in seed_canonical:
        mol = Chem.MolFromSmiles(smiles)
        if mol is not None:
            seed_element_union.update(molecule_element_set(mol))

    rows: List[Dict[str, Any]] = []
    seen: Set[str] = set()
    pass_count = 0
    progress = ProgressBar("Filter", len(raw_records), mode=getattr(config, "progress", "auto"))
    for record in raw_records:
        strategy = str(record.get("target_strategy", ""))
        new_smiles = str(record.get("new_smiles", "")).strip()
        canonical = canonicalize_smiles(new_smiles)
        valid, reasons, desc = validate_neutral_single_component_smiles(canonical or new_smiles)

        if _has_shorthand_notation(new_smiles):
            reasons.append("shorthand_notation")
        if not canonical:
            reasons.append("canonicalization_failed")
        if canonical and canonical in seed_canonical:
            reasons.append("copied_seed")
        if canonical and canonical in seen:
            reasons.append("duplicate_candidate")
        if canonical and _has_reactive_pattern(canonical):
            reasons.append("reactive_pattern")

        if canonical:
            mol = Chem.MolFromSmiles(canonical)
            if mol is not None:
                candidate_elements = set(molecule_element_set(mol))
                if "F" not in candidate_elements:
                    reasons.append("missing_fluorine")
                element_subset_ok = candidate_elements.issubset(seed_element_union)
                if not element_subset_ok:
                    reasons.append("outside_seed_element_space")

            bounds = descriptor_bounds.get(strategy, descriptor_bounds["A"])
            mw = float(desc.get("mw", 0.0))
            heavy = float(desc.get("n_heavy_atoms", 0.0))
            if mw < bounds["mw_min"] or mw > bounds["mw_max"]:
                reasons.append("mw_outside_strategy_envelope")
            if heavy < bounds["heavy_min"] or heavy > bounds["heavy_max"]:
                reasons.append("heavy_atoms_outside_strategy_envelope")

        local_rule_pass = valid and len(reasons) == 0
        pubchem_result = pubchem_validator.validate(canonical or "", local_rule_pass=local_rule_pass)
        if pubchem_result.status == "not_found":
            reasons.append("pubchem_not_found")
        elif pubchem_result.status == "pending":
            reasons.append("pubchem_pending")

        rule_pass = local_rule_pass and pubchem_result.status in {"found", "skipped_disabled"}
        if rule_pass:
            pass_count += 1
        if canonical:
            seen.add(canonical)

        rows.append(
            {
                **record,
                "smiles_canonical": canonical,
                "rule_pass": bool(rule_pass),
                "rule_fail_reason": ";".join(dict.fromkeys(reasons)),
                "pubchem_checked": bool(pubchem_result.checked),
                "pubchem_status": pubchem_result.status,
                "pubchem_cids": ";".join(str(cid) for cid in pubchem_result.cids),
                "pubchem_error": pubchem_result.error,
                "pubchem_query_smiles": pubchem_result.query_smiles,
                "electrolyte_family": desc.get("electrolyte_family") or classify_electrolyte_family(canonical or ""),
                "mw": desc.get("mw"),
                "n_atoms": desc.get("n_atoms"),
                "n_heavy_atoms": desc.get("n_heavy_atoms"),
                "formula_rdkit": desc.get("formula_rdkit"),
                "formal_charge": desc.get("formal_charge"),
                "n_fragments": desc.get("n_fragments"),
                "element_set": desc.get("element_set"),
            }
        )
        progress.update(1, suffix=f"pass={pass_count}")
    progress.close()

    df = pd.DataFrame(rows)
    write_csv(df, config.output_dir / "filtered" / "candidates_filtered.csv")
    return df
