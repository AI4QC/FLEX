import os

from job_utils import run_cmd


def prepare_mol_files(xyz_path: str, work_path: str, mol_name: str) -> None:
    """
    Convert a single-molecule XYZ file to MOL2 and PDB.

    This step is independent of any MD engine and can be reused
    by different backends (Gromacs, LAMMPS, OpenMM, etc.).
    """
    os.makedirs(work_path, exist_ok=True)

    mol2_out = os.path.join(work_path, f"{mol_name}.mol2")
    pdb_out = os.path.join(work_path, f"{mol_name}.pdb")

    run_cmd(f"obabel -ixyz {xyz_path} -omol2 -O {mol2_out} --gen3d", cwd=work_path)
    run_cmd(f"obabel -ixyz {xyz_path} -opdb -O {pdb_out} --gen3d", cwd=work_path)

