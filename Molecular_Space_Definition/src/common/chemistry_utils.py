from __future__ import annotations

from typing import Dict, List, Optional, Tuple

from rdkit import Chem
from rdkit.Chem import Descriptors
from rdkit.Chem.rdMolDescriptors import CalcMolFormula


CARBONATE_PATTERN = Chem.MolFromSmarts("[O][C](=O)[O]")
ESTER_PATTERN = Chem.MolFromSmarts("[#6][C](=O)[O][#6]")
ETHER_PATTERN = Chem.MolFromSmarts("[#6][O][#6]")
NITRILE_PATTERN = Chem.MolFromSmarts("[C]#[N]")
SULFONE_PATTERN = Chem.MolFromSmarts("[#6,S][S](=O)(=O)[#6,O,N,P,F]")
SULFOXIDE_PATTERN = Chem.MolFromSmarts("[#6,S][S](=O)[#6,O,N,P,F]")
ACETAL_PATTERN = Chem.MolFromSmarts("[C]([O][#6])([O][#6])")
PHOSPHATE_PATTERN = Chem.MolFromSmarts("[P](=O)(O)(O)")
PHOSPHITE_PATTERN = Chem.MolFromSmarts("[P]([O][#6])([O][#6])[O][#6]")


def canonicalize_smiles(smiles: str) -> Optional[str]:
    if not smiles:
        return None
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return None
    return Chem.MolToSmiles(mol, canonical=True)


def sanitize_molecule(mol: Chem.Mol) -> Tuple[bool, Optional[str]]:
    try:
        Chem.SanitizeMol(mol)
        return True, None
    except Exception as exc:
        return False, f"sanitize_error:{exc.__class__.__name__}"


def count_fragments(mol: Chem.Mol) -> int:
    return len(Chem.GetMolFrags(mol))


def total_formal_charge(mol: Chem.Mol) -> int:
    return sum(atom.GetFormalCharge() for atom in mol.GetAtoms())


def compute_basic_descriptors(mol: Chem.Mol) -> Dict[str, float | int | str]:
    return {
        "mw": float(Descriptors.MolWt(mol)),
        "n_atoms": int(mol.GetNumAtoms()),
        "n_heavy_atoms": int(mol.GetNumHeavyAtoms()),
        "formula_rdkit": CalcMolFormula(mol),
    }


def molecule_element_set(mol: Chem.Mol) -> List[str]:
    return sorted({atom.GetSymbol() for atom in mol.GetAtoms()})


def classify_electrolyte_family(smiles: str) -> str:
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return "invalid"
    if PHOSPHATE_PATTERN is not None and mol.HasSubstructMatch(PHOSPHATE_PATTERN):
        return "phosphate"
    if PHOSPHITE_PATTERN is not None and mol.HasSubstructMatch(PHOSPHITE_PATTERN):
        return "phosphite"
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


def validate_neutral_single_component_smiles(smiles: str) -> Tuple[bool, List[str], Dict[str, float | int | str]]:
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

    desc.update(compute_basic_descriptors(mol))
    desc["n_fragments"] = count_fragments(mol)
    desc["formal_charge"] = total_formal_charge(mol)
    desc["element_set"] = ";".join(molecule_element_set(mol))
    desc["electrolyte_family"] = classify_electrolyte_family(smiles)

    if desc["n_fragments"] != 1:
        reasons.append("multi_fragment")
    if desc["formal_charge"] != 0:
        reasons.append("non_neutral")

    return len(reasons) == 0, reasons, desc
