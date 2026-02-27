import glob
import os
import shutil

from config import N_MOLECULES, TEMPLATE_DIR


SLURM_TEMPLATE = """#!/bin/bash
#SBATCH -J MD_{mol_name}
#SBATCH -p q_ysuan
#SBATCH -o job_%j.log
#SBATCH -n 64

echo "=== Job Started at `date` ==="
echo "Working Directory: $PWD"

# 1. Load GROMACS
spack load gromacs@2024.1

# 2. Activate environment
source ~/.bashrc
conda activate md_lab

export OMP_NUM_THREADS=1

# === GROMACS MD workflow ===
# system_init.gro is expected to be prepared in advance (Packmol, etc.)

echo "--> [Step 1] EM"
gmx_mpi grompp -f em.mdp -c system_init.gro -p topol.top -o em.tpr -maxwarn 2
mpirun gmx_mpi mdrun -deffnm em

echo "--> [Step 2] NVT"
gmx_mpi grompp -f nvt.mdp -c em.gro -p topol.top -o nvt.tpr -maxwarn 2
mpirun gmx_mpi mdrun -deffnm nvt

echo "--> [Step 3] NPT"
gmx_mpi grompp -f npt.mdp -c nvt.gro -p topol.top -o npt.tpr -maxwarn 2
mpirun gmx_mpi mdrun -deffnm npt

echo "--> [Step 4] Production"
gmx_mpi grompp -f prod.mdp -c npt.gro -p topol.top -o prod.tpr -maxwarn 2
mpirun gmx_mpi mdrun -deffnm prod

echo "=== Job Finished at `date` ==="
"""


def prepare_gromacs_topology(mol_name: str, work_path: str) -> None:
    """
    Post-process topology for Gromacs (update [ molecules ] section).

    This is specific to the acpype/GAFF2 + Gromacs workflow,
    but factored out so that the main pipeline can stay backend-agnostic.
    """
    top_file = os.path.join(work_path, f"{mol_name}_GMX.top")
    final_top = os.path.join(work_path, "topol.top")

    with open(top_file, "r", encoding="utf-8") as f:
        lines = f.readlines()

    new_lines = []
    in_mol_section = False
    for line in lines:
        stripped = line.strip()
        if stripped.startswith("[ molecules ]"):
            in_mol_section = True
            new_lines.append(line)
            continue

        if in_mol_section and stripped and not stripped.startswith(";"):
            parts = stripped.split()
            if parts:
                new_lines.append(f"{parts[0]}   {N_MOLECULES}\n")
        else:
            new_lines.append(line)

    with open(final_top, "w", encoding="utf-8") as f:
        f.writelines(new_lines)


def copy_mdp_templates(work_path: str) -> None:
    """Copy common Gromacs .mdp templates into a working directory."""
    for mdp in glob.glob(os.path.join(TEMPLATE_DIR, "*.mdp")):
        shutil.copy(mdp, work_path)


def write_slurm_script(mol_name: str, work_path: str) -> str:
    """Write the Slurm submission script for a single Gromacs job."""
    slurm_content = SLURM_TEMPLATE.format(mol_name=mol_name)
    slurm_path = os.path.join(work_path, "run.slurm")
    with open(slurm_path, "w", encoding="utf-8") as f:
        f.write(slurm_content)
    return slurm_path

