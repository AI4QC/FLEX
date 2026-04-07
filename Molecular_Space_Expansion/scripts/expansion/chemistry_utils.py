from __future__ import annotations

import logging
from typing import Dict, List, Optional, Tuple

from rdkit import Chem
from rdkit.Chem import Descriptors
from rdkit.Chem.rdMolDescriptors import CalcMolFormula

from .expansion_config import ExpansionConfig


logger = logging.getLogger(__name__)


CARBONATE_PATTERN = Chem.MolFromSmarts("[O][C](=O)[O]")
ESTER_PATTERN = Chem.MolFromSmarts("[#6][C](=O)[O][#6]")
ETHER_PATTERN = Chem.MolFromSmarts("[#6][O][#6]")
NITRILE_PATTERN = Chem.MolFromSmarts("[C]#[N]")
SULFONE_PATTERN = Chem.MolFromSmarts("[#6,S][S](=O)(=O)[#6,O,N,F]")
SULFOXIDE_PATTERN = Chem.MolFromSmarts("[#6,S][S](=O)[#6,O,N,F]")
ACETAL_PATTERN = Chem.MolFromSmarts("[C]([O][#6])([O][#6])")


def canonicalize_smiles(smiles: str) -> Optional[str]:
    """
    Convert a SMILES string to its RDKit canonical form.

    Returns None if the SMILES cannot be parsed.
    """
    if not smiles:
        return None
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return None
    return Chem.MolToSmiles(mol, canonical=True)


def compute_basic_descriptors(mol: Chem.Mol) -> Dict[str, float | int | str]:
    """
    Compute basic molecular descriptors used for rule filtering.
    """
    mw = float(Descriptors.MolWt(mol))
    n_atoms = mol.GetNumAtoms()
    n_heavy_atoms = mol.GetNumHeavyAtoms()
    formula = CalcMolFormula(mol)
    return {
        "mw": mw,
        "n_atoms": n_atoms,
        "n_heavy_atoms": n_heavy_atoms,
        "formula_rdkit": formula,
    }


def check_allowed_elements(mol: Chem.Mol, allowed: set[str]) -> bool:
    """
    Check that all element symbols in the molecule are within the
    allowed set.
    """
    for atom in mol.GetAtoms():
        if atom.GetSymbol() not in allowed:
            return False
    return True


def sanitize_molecule(mol: Chem.Mol) -> Tuple[bool, Optional[str]]:
    """
    Run RDKit sanitization and report success and failure reason.
    """
    try:
        Chem.SanitizeMol(mol)
        return True, None
    except Exception as exc:  # RDKit raises generic Exception here
        return False, f"sanitize_error:{exc.__class__.__name__}"


def count_fragments(mol: Chem.Mol) -> int:
    """
    Return the number of disconnected fragments in a molecule.
    """
    return len(Chem.GetMolFrags(mol))


def total_formal_charge(mol: Chem.Mol) -> int:
    """
    Return the sum of formal charges over all atoms.
    """
    return sum(atom.GetFormalCharge() for atom in mol.GetAtoms())


def assess_llm_seed_eligibility(
    smiles: str,
    config: ExpansionConfig,
) -> Tuple[bool, List[str], Dict[str, float | int | str]]:
    """
    Decide whether a seed molecule is suitable as a starting point for
    neutral organic LLM expansion.
    """
    rule_valid, reasons, desc = apply_rule_filters(smiles, config)
    if not smiles:
        return False, ["empty_smiles"], desc

    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return False, ["parse_error"], desc

    fragments = count_fragments(mol)
    charge = total_formal_charge(mol)
    desc = dict(desc)
    desc["n_fragments"] = fragments
    desc["formal_charge"] = charge

    if fragments != 1:
        reasons.append("multi_fragment_seed")
    if charge != 0:
        reasons.append("non_neutral_seed")

    eligible = (
        rule_valid
        and fragments == 1
        and charge == 0
    )
    return eligible, reasons, desc


def classify_electrolyte_family(smiles: str) -> str:
    """
    Assign a coarse electrolyte family label used for more coherent LLM batching.
    """
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return "invalid"
    if CARBONATE_PATTERN is not None and mol.HasSubstructMatch(CARBONATE_PATTERN):
        return "carbonate"
    if SULFONE_PATTERN is not None and mol.HasSubstructMatch(SULFONE_PATTERN):
        return "sulfone"
    if SULFOXIDE_PATTERN is not None and mol.HasSubstructMatch(SULFOXIDE_PATTERN):
        return "sulfoxide"
    if NITRILE_PATTERN is not None and mol.HasSubstructMatch(NITRILE_PATTERN):
        return "nitrile"
    if ESTER_PATTERN is not None and mol.HasSubstructMatch(ESTER_PATTERN):
        return "ester"
    if ACETAL_PATTERN is not None and mol.HasSubstructMatch(ACETAL_PATTERN):
        return "acetal"
    if ETHER_PATTERN is not None and mol.HasSubstructMatch(ETHER_PATTERN):
        return "ether"
    return "other"


def apply_rule_filters(
    smiles: str, config: ExpansionConfig
) -> Tuple[bool, List[str], Dict[str, float | int | str]]:
    """
    Apply simple chemistry rules to filter unrealistic molecules.

    Rules:
    - SMILES must parse.
    - RDKit sanitization must succeed.
    - Elements must be within the allowed set.
    - Molecular weight within [mw_min, mw_max].
    - Atom count within [n_atoms_min, n_atoms_max].
    """
    reasons: List[str] = []
    desc: Dict[str, float | int | str] = {}

    if not smiles:
        return False, ["empty_smiles"], desc

    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return False, ["parse_error"], desc

    ok, sanitize_reason = sanitize_molecule(mol)
    if not ok:
        reasons.append(sanitize_reason or "sanitize_error")

    desc = compute_basic_descriptors(mol)
    mw = desc["mw"]  # type: ignore[assignment]
    n_atoms = desc["n_atoms"]  # type: ignore[assignment]

    allowed_elements = set(config.allowed_elements)
    if not check_allowed_elements(mol, allowed_elements):
        reasons.append("forbidden_element")

    if mw < config.mw_min or mw > config.mw_max:
        reasons.append("mw_out_of_range")

    if n_atoms < config.n_atoms_min or n_atoms > config.n_atoms_max:
        reasons.append("n_atoms_out_of_range")

    rule_valid = len(reasons) == 0
    return rule_valid, reasons, desc


