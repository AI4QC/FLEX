import math
import os
import re
from typing import Dict, List, Optional, Tuple


HARTREE_TO_EV = 27.211386245988

ATOMIC_NUMBER_TO_SYMBOL = {
    1: "H",
    2: "He",
    3: "Li",
    4: "Be",
    5: "B",
    6: "C",
    7: "N",
    8: "O",
    9: "F",
    10: "Ne",
    11: "Na",
    12: "Mg",
    13: "Al",
    14: "Si",
    15: "P",
    16: "S",
    17: "Cl",
    18: "Ar",
    19: "K",
    20: "Ca",
    35: "Br",
    53: "I",
}


def safe_float(value: Optional[str]) -> Optional[float]:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def hartree_to_ev(value: Optional[float]) -> Optional[float]:
    if value is None:
        return None
    return value * HARTREE_TO_EV


def parse_route_from_gjf(gjf_path: str) -> Optional[str]:
    if not os.path.exists(gjf_path):
        return None

    try:
        with open(gjf_path, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                stripped = line.strip()
                if stripped.startswith("#"):
                    return stripped
    except OSError:
        return None

    return None


def parse_charge_and_multiplicity_from_gjf(gjf_path: str) -> Tuple[Optional[int], Optional[int]]:
    if not os.path.exists(gjf_path):
        return None, None

    try:
        with open(gjf_path, "r", encoding="utf-8", errors="ignore") as f:
            lines = [line.rstrip("\n") for line in f]
    except OSError:
        return None, None

    blank_indices = [i for i, line in enumerate(lines) if not line.strip()]
    if len(blank_indices) < 2:
        return None, None

    start_idx = blank_indices[1] + 2
    if start_idx >= len(lines):
        return None, None

    parts = lines[start_idx].split()
    if len(parts) < 2:
        return None, None

    try:
        return int(parts[0]), int(parts[1])
    except ValueError:
        return None, None


def parse_step2_summary(summary_csv_path: str) -> Dict[str, Dict[str, object]]:
    import pandas as pd

    if not os.path.exists(summary_csv_path):
        return {}

    df = pd.read_csv(summary_csv_path)
    if "ID" not in df.columns:
        return {}

    return {
        str(row["ID"]): row.to_dict()
        for _, row in df.iterrows()
    }


def parse_multiwfn_csv(csv_path: str) -> Dict[str, Dict[str, object]]:
    import pandas as pd

    if not os.path.exists(csv_path):
        return {}

    df = pd.read_csv(csv_path)
    id_col = "molecule_id" if "molecule_id" in df.columns else "ID"
    if id_col not in df.columns:
        return {}

    results: Dict[str, Dict[str, object]] = {}
    for _, row in df.iterrows():
        row_dict = row.to_dict()
        mol_id = str(row_dict.get(id_col))
        row_dict["molecule_id"] = mol_id
        results[mol_id] = row_dict
    return results


def parse_gaussian_log(log_path: str) -> Dict[str, object]:
    with open(log_path, "r", encoding="utf-8", errors="ignore") as f:
        content = f.read()

    lines = content.splitlines()
    normal_termination = "Normal termination" in content

    charge = None
    multiplicity = None
    for line in lines:
        if "Charge =" in line and "Multiplicity =" in line:
            match = re.search(r"Charge\s*=\s*(-?\d+)\s+Multiplicity\s*=\s*(\d+)", line)
            if match:
                charge = int(match.group(1))
                multiplicity = int(match.group(2))
                break

    scf_energies = re.findall(r"SCF Done:\s+E\([RU]?[A-Za-z0-9]+\)\s+=\s+(-?\d+\.\d+)", content)
    electronic_energy_hartree = safe_float(scf_energies[-1]) if scf_energies else None

    freq_values: List[float] = []
    for line in lines:
        if "Frequencies --" in line:
            parts = line.split("--", 1)
            if len(parts) < 2:
                continue
            for token in parts[1].split():
                value = safe_float(token)
                if value is not None:
                    freq_values.append(value)

    imag_freq_count = sum(1 for value in freq_values if value < 0.0)

    homo_hartree = None
    lumo_hartree = None
    occ_vals: List[float] = []
    virt_vals: List[float] = []
    for line in lines:
        occ_match = re.search(r"Alpha\s+occ\.\s+eigenvalues --\s+([-\d.\s]+)", line)
        if occ_match:
            occ_vals.extend(
                value for value in (safe_float(x) for x in occ_match.group(1).split())
                if value is not None
            )

        virt_match = re.search(r"Alpha\s+virt\.\s+eigenvalues --\s+([-\d.\s]+)", line)
        if virt_match:
            virt_vals.extend(
                value for value in (safe_float(x) for x in virt_match.group(1).split())
                if value is not None
            )

    if occ_vals:
        homo_hartree = occ_vals[-1]
    if virt_vals:
        lumo_hartree = virt_vals[0]

    dipole_debye = None
    dipole_matches = re.findall(r"Tot=\s*(-?\d+\.\d+)", content)
    if dipole_matches:
        dipole_debye = safe_float(dipole_matches[-1])

    zpve = _match_float(content, r"Zero-point correction=\s+(-?\d+\.\d+)")
    thermal_corr_energy = _match_float(content, r"Thermal correction to Energy=\s+(-?\d+\.\d+)")
    thermal_corr_enthalpy = _match_float(content, r"Thermal correction to Enthalpy=\s+(-?\d+\.\d+)")
    thermal_corr_gibbs = _match_float(content, r"Thermal correction to Gibbs Free Energy=\s+(-?\d+\.\d+)")

    u0 = _match_float(content, r"Sum of electronic and zero-point Energies=\s+(-?\d+\.\d+)")
    u298 = _match_float(content, r"Sum of electronic and thermal Energies=\s+(-?\d+\.\d+)")
    h298 = _match_float(content, r"Sum of electronic and thermal Enthalpies=\s+(-?\d+\.\d+)")
    g298 = _match_float(content, r"Sum of electronic and thermal Free Energies=\s+(-?\d+\.\d+)")
    cv = _parse_cv(lines)

    geometry = _parse_last_standard_orientation(lines)

    gap_hartree = None
    gap_ev = None
    if homo_hartree is not None and lumo_hartree is not None:
        gap_hartree = lumo_hartree - homo_hartree
        gap_ev = hartree_to_ev(gap_hartree)

    return {
        "converged": normal_termination,
        "charge": charge,
        "multiplicity": multiplicity,
        "imag_freq_count": imag_freq_count,
        "electronic_energy_hartree": electronic_energy_hartree,
        "electronic_energy_eV": hartree_to_ev(electronic_energy_hartree),
        "homo_hartree": homo_hartree,
        "lumo_hartree": lumo_hartree,
        "gap_hartree": gap_hartree,
        "homo_eV": hartree_to_ev(homo_hartree),
        "lumo_eV": hartree_to_ev(lumo_hartree),
        "gap_eV": gap_ev,
        "dipole_moment_debye": dipole_debye,
        "zpve_hartree": zpve,
        "thermal_correction_energy_hartree": thermal_corr_energy,
        "thermal_correction_enthalpy_hartree": thermal_corr_enthalpy,
        "thermal_correction_gibbs_hartree": thermal_corr_gibbs,
        "u0_hartree": u0,
        "u298_hartree": u298,
        "h298_hartree": h298,
        "g298_hartree": g298,
        "cv_cal_mol_k": cv,
        "optimized_geometry_xyz": geometry,
    }


def write_xyz(xyz_text: Optional[str], output_path: str) -> bool:
    if not xyz_text:
        return False

    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        f.write(xyz_text)
    return True


def _match_float(text: str, pattern: str) -> Optional[float]:
    match = re.search(pattern, text)
    if not match:
        return None
    return safe_float(match.group(1))


def _parse_cv(lines: List[str]) -> Optional[float]:
    for idx, line in enumerate(lines):
        if "E (Thermal)" in line and "CV" in line and "S" in line:
            for next_line in lines[idx + 1: idx + 10]:
                stripped = next_line.strip()
                if not stripped:
                    continue
                if stripped.startswith("Total"):
                    parts = stripped.split()
                    if len(parts) >= 3:
                        return safe_float(parts[2])
    return None


def _parse_last_standard_orientation(lines: List[str]) -> Optional[str]:
    orientation_indices = [i for i, line in enumerate(lines) if "Standard orientation:" in line]
    if not orientation_indices:
        return None

    last_idx = orientation_indices[-1]
    start_data = last_idx + 5
    atoms: List[str] = []

    for i in range(start_data, len(lines)):
        stripped = lines[i].strip()
        if stripped.startswith("---"):
            break
        parts = stripped.split()
        if len(parts) < 6:
            continue

        atomic_number = int(parts[1])
        symbol = ATOMIC_NUMBER_TO_SYMBOL.get(atomic_number, str(atomic_number))
        x = float(parts[3])
        y = float(parts[4])
        z = float(parts[5])
        atoms.append(f"{symbol} {x:.8f} {y:.8f} {z:.8f}")

    if not atoms:
        return None

    return f"{len(atoms)}\nParsed from Gaussian log\n" + "\n".join(atoms) + "\n"
