import shutil
import subprocess
from pathlib import Path

from config import GMX_MODULE, NUM_MOLS, TARGET_DENSITY, logger


class MDBuilder:
    @staticmethod
    def generate_mdp(out_dir: Path):
        mdp_templates = {
            "em.mdp": (
                "integrator = steep\n"
                "emtol = 10.0\n"
                "emstep = 0.01\n"
                "nsteps = 100000\n"
                "cutoff-scheme = Verlet\n"
                "vdwtype = Cut-off\n"
                "rvdw = 1.2\n"
                "coulombtype = PME\n"
                "rcoulomb = 1.2\n"
                "pbc = xyz\n"
            ),
            "nvt.mdp": (
                "integrator = md\n"
                "dt = 0.001\n"
                "nsteps = 200000\n"
                "nstxout-compressed = 5000\n"
                "nstenergy = 1000\n"
                "nstlog = 1000\n"
                "continuation = no\n"
                "constraint_algorithm = lincs\n"
                "constraints = h-bonds\n"
                "cutoff-scheme = Verlet\n"
                "nstlist = 20\n"
                "rvdw = 1.2\n"
                "coulombtype = PME\n"
                "rcoulomb = 1.2\n"
                "tcoupl = V-rescale\n"
                "tc-grps = System\n"
                "tau_t = 1.0\n"
                "ref_t = 298.15\n"
                "pcoupl = no\n"
                "gen_vel = yes\n"
                "gen_temp = 298.15\n"
                "pbc = xyz\n"
            ),
            "md.mdp": (
                "integrator = md\n"
                "dt = 0.002\n"
                "nsteps = 5000000\n"
                "nstxout-compressed = 5000\n"
                "nstenergy = 5000\n"
                "nstlog = 5000\n"
                "continuation = yes\n"
                "constraint_algorithm = lincs\n"
                "constraints = h-bonds\n"
                "cutoff-scheme = Verlet\n"
                "nstlist = 20\n"
                "rvdw = 1.2\n"
                "coulombtype = PME\n"
                "rcoulomb = 1.2\n"
                "tcoupl = V-rescale\n"
                "tc-grps = System\n"
                "tau_t = 1.0\n"
                "ref_t = 298.15\n"
                "pcoupl = C-rescale\n"
                "pcoupltype = isotropic\n"
                "tau_p = 2.5\n"
                "ref_p = 1.0\n"
                "compressibility = 4.5e-5\n"
                "refcoord_scaling = com\n"
                "gen_vel = no\n"
                "pbc = xyz\n"
            ),
        }
        for name, content in mdp_templates.items():
            with open(out_dir / name, "w", encoding="utf-8") as f:
                f.write(content)

    @staticmethod
    def prepare_system(mol_name: str, pdb_path: Path, mw: float, work_dir: Path):
        gro_file = work_dir / f"{mol_name}.acpype/{mol_name}_GMX.gro"
        top_file = work_dir / f"{mol_name}.acpype/{mol_name}_GMX.top"

        if not top_file.exists():
            cmd_acpype = ["acpype", "-i", pdb_path.name, "-c", "bcc", "-a", "gaff2", "-b", mol_name, "-n", "0"]
            try:
                subprocess.run(
                    cmd_acpype,
                    cwd=work_dir,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=True,
                )
                logger.info(f"[{mol_name}] ACPYPE topology generated.")
            except subprocess.CalledProcessError:
                raise RuntimeError("ACPYPE execution failed.")

        mass_g = (NUM_MOLS * mw) / 6.022e23
        vol_cm3 = mass_g / TARGET_DENSITY
        box_size = round((vol_cm3 * 1e21) ** (1 / 3), 3)

        box_gro = work_dir / "box.gro"
        if not box_gro.exists():
            cmd = (
                f"{GMX_MODULE} && gmx_mpi insert-molecules -ci {gro_file} "
                f"-box {box_size} {box_size} {box_size} -nmol {NUM_MOLS} "
                f"-scale 0.57 -try 20000 -seed 42 -o {box_gro}"
            )
            try:
                subprocess.run(
                    cmd,
                    shell=True,
                    executable="/bin/bash",
                    cwd=work_dir,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=True,
                )
                logger.info(f"[{mol_name}] Simulation box built ({box_size} nm).")
            except subprocess.CalledProcessError:
                raise RuntimeError("Box building failed.")

        system_top = work_dir / "system.top"
        if not system_top.exists():
            with open(gro_file, encoding="utf-8", errors="ignore") as f:
                atoms_per_mol = int(f.readlines()[1].strip())
            with open(box_gro, encoding="utf-8", errors="ignore") as f:
                total_atoms = int(f.readlines()[1].strip())
            actual_mols = total_atoms // atoms_per_mol

            for itp in top_file.parent.glob("*.itp"):
                shutil.copy(itp, work_dir)

            with open(top_file, encoding="utf-8", errors="ignore") as f:
                lines = f.readlines()
            with open(system_top, "w", encoding="utf-8") as f:
                in_mols = False
                for line in lines:
                    if line.strip().startswith("[ molecules ]"):
                        in_mols = True
                        f.write(line)
                        continue
                    if in_mols and line.strip() and not line.startswith(";"):
                        continue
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

set -euo pipefail

STATUS_FILE="job_state.txt"
CURRENT_STAGE="QUEUE"
ENERGY_PROPS=(Density Potential Enthalpy Temperature Volume)

write_status() {{
    local status="$1"
    local stage="$2"
    local message="${{3:-}}"
    {{
        printf 'status=%s\\n' "$status"
        printf 'stage=%s\\n' "$stage"
        printf 'timestamp=%s\\n' "$(date -Is)"
        printf 'job_id=%s\\n' "${{SLURM_JOB_ID:-}}"
        printf 'message=%s\\n' "$message"
    }} > "$STATUS_FILE"
}}

on_error() {{
    local rc=$?
    write_status "FAILED" "$CURRENT_STAGE" "exit_code_${{rc}}"
    exit "$rc"
}}

on_interrupt() {{
    write_status "INTERRUPTED" "$CURRENT_STAGE" "received_signal"
    exit 143
}}

run_mdrun() {{
    local deffnm="$1"
    if [[ -f "${{deffnm}}.cpt" ]]; then
        mpirun -np 8 gmx_mpi mdrun -deffnm "$deffnm" -ntomp 7 -cpi "${{deffnm}}.cpt" -append
    else
        mpirun -np 8 gmx_mpi mdrun -deffnm "$deffnm" -ntomp 7
    fi
}}

trap on_error ERR
trap on_interrupt INT TERM

{GMX_MODULE}
export OMP_NUM_THREADS=7

write_status "RUNNING" "ENV" "gromacs_environment_ready"

if [[ -f em.gro ]]; then
    echo ">>> 1. Energy Minimization already completed, skipping"
else
    CURRENT_STAGE="EM"
    write_status "RUNNING" "$CURRENT_STAGE" "energy_minimization"
    gmx_mpi grompp -f em.mdp -c box.gro -p system.top -o em.tpr -maxwarn 1
    run_mdrun em
fi

if [[ -f nvt.gro ]]; then
    echo ">>> 2. NVT Equilibration already completed, skipping"
else
    CURRENT_STAGE="NVT"
    write_status "RUNNING" "$CURRENT_STAGE" "nvt_equilibration"
    gmx_mpi grompp -f nvt.mdp -c em.gro -p system.top -o nvt.tpr -maxwarn 1
    run_mdrun nvt
fi

if [[ -f md.gro && -f md.edr && -f md.xtc ]]; then
    echo ">>> 3. Production MD already completed, skipping"
else
    CURRENT_STAGE="MD"
    write_status "RUNNING" "$CURRENT_STAGE" "production_md"
    gmx_mpi grompp -f md.mdp -c nvt.gro -t nvt.cpt -p system.top -o md.tpr -maxwarn 1
    run_mdrun md
fi

CURRENT_STAGE="ANALYZE"
write_status "RUNNING" "$CURRENT_STAGE" "extracting_properties"
for PROP in "${{ENERGY_PROPS[@]}}"; do
    if [[ -f "energy_${{PROP}}.log" ]]; then
        echo ">>> Property $PROP already extracted, skipping"
        continue
    fi
    printf "%s\\n0\\n" "$PROP" | gmx_mpi energy -f md.edr -b 2000 -o "${{PROP}}.xvg" > "energy_${{PROP}}.log" 2>&1
done

CURRENT_STAGE="DONE"
write_status "COMPLETED" "$CURRENT_STAGE" "workflow_finished"
echo ">>> DONE"
"""
        with open(script, "w", encoding="utf-8") as f:
            f.write(content)
        return script
