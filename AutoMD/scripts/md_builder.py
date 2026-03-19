# script/md_builder.py
import subprocess
import shutil
from pathlib import Path
from config import logger, NUM_MOLS, TARGET_DENSITY, GMX_MODULE

class MDBuilder:
    @staticmethod
    def generate_mdp(out_dir: Path):
        mdp_templates = {
            "em.mdp": "integrator = steep\nemtol = 10.0\nemstep = 0.01\nnsteps = 100000\ncutoff-scheme = Verlet\nvdwtype = Cut-off\nrvdw = 1.2\ncoulombtype = PME\nrcoulomb = 1.2\npbc = xyz\n",
            "nvt.mdp": "integrator = md\ndt = 0.001\nnsteps = 200000\nnstxout-compressed = 5000\nnstenergy = 1000\nnstlog = 1000\ncontinuation = no\nconstraint_algorithm = lincs\nconstraints = h-bonds\ncutoff-scheme = Verlet\nnstlist = 20\nrvdw = 1.2\ncoulombtype = PME\nrcoulomb = 1.2\ntcoupl = V-rescale\ntc-grps = System\ntau_t = 1.0\nref_t = 298.15\npcoupl = no\ngen_vel = yes\ngen_temp = 298.15\npbc = xyz\n",
            "md.mdp": "integrator = md\ndt = 0.002\nnsteps = 5000000\nnstxout-compressed = 5000\nnstenergy = 5000\nnstlog = 5000\ncontinuation = yes\nconstraint_algorithm = lincs\nconstraints = h-bonds\ncutoff-scheme = Verlet\nnstlist = 20\nrvdw = 1.2\ncoulombtype = PME\nrcoulomb = 1.2\ntcoupl = V-rescale\ntc-grps = System\ntau_t = 1.0\nref_t = 298.15\npcoupl = C-rescale\npcoupltype = isotropic\ntau_p = 2.5\nref_p = 1.0\ncompressibility = 4.5e-5\nrefcoord_scaling = com\ngen_vel = no\npbc = xyz\n"
        }
        for name, content in mdp_templates.items():
            with open(out_dir / name, "w") as f:
                f.write(content)

    @staticmethod
    def prepare_system(mol_name: str, pdb_path: Path, mw: float, work_dir: Path):
        gro_file = work_dir / f"{mol_name}.acpype/{mol_name}_GMX.gro"
        top_file = work_dir / f"{mol_name}.acpype/{mol_name}_GMX.top"

        # 1. Topology via ACPYPE
        if not top_file.exists():
            cmd_acpype =["acpype", "-i", pdb_path.name, "-c", "bcc", "-a", "gaff2", "-b", mol_name, "-n", "0"]
            try:
                subprocess.run(cmd_acpype, cwd=work_dir, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
                logger.info(f"[{mol_name}] ACPYPE topology generated.")
            except subprocess.CalledProcessError:
                raise RuntimeError("ACPYPE execution failed.")

        # 2. Box Size Calculation
        mass_g = (NUM_MOLS * mw) / 6.022e23
        vol_cm3 = mass_g / TARGET_DENSITY
        box_size = round((vol_cm3 * 1e21) ** (1/3), 3)

        # 3. Build Box
        box_gro = work_dir / "box.gro"
        if not box_gro.exists():
            cmd = f"{GMX_MODULE} && gmx_mpi insert-molecules -ci {gro_file} -box {box_size} {box_size} {box_size} -nmol {NUM_MOLS} -scale 0.57 -try 20000 -seed 42 -o {box_gro}"
            try:
                subprocess.run(cmd, shell=True, executable="/bin/bash", cwd=work_dir, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
                logger.info(f"[{mol_name}] Simulation box built ({box_size} nm).")
            except subprocess.CalledProcessError:
                raise RuntimeError("Box building failed.")

        # 4. Fix Topology
        system_top = work_dir / "system.top"
        if not system_top.exists():
            with open(gro_file) as f: atoms_per_mol = int(f.readlines()[1].strip())
            with open(box_gro) as f: total_atoms = int(f.readlines()[1].strip())
            actual_mols = total_atoms // atoms_per_mol

            for itp in top_file.parent.glob("*.itp"): shutil.copy(itp, work_dir)

            with open(top_file) as f: lines = f.readlines()
            with open(system_top, "w") as f:
                in_mols = False
                for line in lines:
                    if line.strip().startswith("[ molecules ]"):
                        in_mols = True
                        f.write(line)
                        continue
                    if in_mols and line.strip() and not line.startswith(";"): continue
                    f.write(line)
                f.write(f"{mol_name}    {actual_mols}\n")

    @staticmethod
    def create_slurm_script(mol_name: str, work_dir: Path):
        script = work_dir / f"run_md_{mol_name}.sh"
        content = f"""#!/bin/bash
#SBATCH -J gmx_{mol_name}
#SBATCH -p q_ysuan
#SBATCH -o job_%j.log
#SBATCH -n 56
#SBATCH -N 1

{GMX_MODULE}
export OMP_NUM_THREADS=7

echo ">>> 1. Energy Minimization"
gmx_mpi grompp -f em.mdp -c box.gro -p system.top -o em.tpr -maxwarn 1
mpirun -np 8 gmx_mpi mdrun -deffnm em -ntomp 7

echo ">>> 2. NVT Equilibration"
gmx_mpi grompp -f nvt.mdp -c em.gro -p system.top -o nvt.tpr -maxwarn 1
mpirun -np 8 gmx_mpi mdrun -deffnm nvt -ntomp 7

echo ">>> 3. Production MD"
gmx_mpi grompp -f md.mdp -c nvt.gro -t nvt.cpt -p system.top -o md.tpr -maxwarn 1
mpirun -np 8 gmx_mpi mdrun -deffnm md -ntomp 7

echo ">>> 4. Property Extraction (Skipping first 2ns)"
for PROP in Density Potential Enthalpy Temperature Volume; do
    echo -e "${{PROP}}\\n0" | gmx_mpi energy -f md.edr -b 2000 -o ${{PROP}}.xvg > energy_${{PROP}}.log 2>&1
done

echo ">>> DONE"
"""
        with open(script, "w") as f: f.write(content)
        return script