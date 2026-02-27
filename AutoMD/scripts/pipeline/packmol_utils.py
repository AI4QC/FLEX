import os
import subprocess

from rdkit import Chem
from rdkit.Chem import Descriptors

from config import N_MOLECULES
from job_utils import run_cmd, logger


def estimate_box_length_from_density(mol2_path: str, n_molecules: int | None = None, init_density: float = 0.8) -> float:
    """
    Estimate cubic box length (nm) from target density.

    This only depends on the molecular mass and is therefore
    independent of the downstream MD engine.
    """
    if n_molecules is None:
        n_molecules = N_MOLECULES

    mol = Chem.MolFromMol2File(mol2_path, removeHs=False)
    mw = Descriptors.ExactMolWt(mol) if mol else 100.0

    vol_nm3 = (n_molecules * mw) / (602.2 * init_density)
    box_L = round(vol_nm3 ** (1.0 / 3.0) + 0.2, 3)
    logger.info("Packmol Build: Box=%s nm, MW=%.1f", box_L, mw)
    return box_L


def build_box_with_packmol(mol_name: str, work_path: str, n_molecules: int | None = None) -> str:
    """
    Use Packmol to build a molecular box and convert to a GRO file.

    Returns the path to the generated GRO file (system_init.gro).
    """
    if n_molecules is None:
        n_molecules = N_MOLECULES

    os.makedirs(work_path, exist_ok=True)
    mol2_file = os.path.join(work_path, f"{mol_name}.mol2")

    box_L = estimate_box_length_from_density(mol2_file, n_molecules=n_molecules)
    box_angstrom = box_L * 10.0

    pack_inp = f"""
tolerance 2.0
filetype pdb
output system_init.pdb

structure {mol_name}.pdb
  number {n_molecules}
  inside box 0. 0. 0. {box_angstrom} {box_angstrom} {box_angstrom}
end structure
"""
    pack_inp_path = os.path.join(work_path, "pack.inp")
    with open(pack_inp_path, "w", encoding="utf-8") as f:
        f.write(pack_inp)

    # Run Packmol
    with open(pack_inp_path, "r", encoding="utf-8") as infile:
        with open(os.path.join(work_path, "packmol.log"), "w", encoding="utf-8") as outfile:
            subprocess.run("packmol", stdin=infile, stdout=outfile, cwd=work_path, check=True)

    # Convert to GRO using OpenBabel and fix box vector
    run_cmd("obabel -ipdb system_init.pdb -ogro -O system_init_raw.gro", cwd=work_path)

    raw_gro = os.path.join(work_path, "system_init_raw.gro")
    final_gro = os.path.join(work_path, "system_init.gro")

    with open(raw_gro, "r", encoding="utf-8") as f:
        lines = f.readlines()

    lines[-1] = f"   {box_L:.5f}   {box_L:.5f}   {box_L:.5f}\n"

    with open(final_gro, "w", encoding="utf-8") as f:
        f.writelines(lines)

    return final_gro

