import glob
import logging
import os
import subprocess
import time

from config import (
    CHECK_INTERVAL,
    LOG_FILE,
    MAX_CONCURRENT_JOBS,
    WORK_DIR,
    XYZ_DIR,
)
from gromacs_backend import copy_mdp_templates, prepare_gromacs_topology, write_slurm_script
from job_utils import get_running_jobs_count
from molecule_prep import prepare_mol_files
from packmol_utils import build_box_with_packmol


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
    handlers=[logging.FileHandler(LOG_FILE), logging.StreamHandler()],
)
logger = logging.getLogger(__name__)


def submit_gromacs_job(mol_name: str, mol_dir: str) -> None:
    """
    Full per-molecule workflow using the modular building blocks.

    The high-level pipeline (XYZ -> mol2/pdb -> box -> MD engine + scheduler)
    is generic; only this function is Gromacs/Slurm-specific.
    """
    prepare_mol_files(
        xyz_path=os.path.join(XYZ_DIR, f"{mol_name}.xyz"),
        work_path=mol_dir,
        mol_name=mol_name,
    )

    # Topology and coordinates
    # Note: generation of GAFF/acpype topology is still done by the existing
    # 01_build_and_submit.py logic. Here we only show how to plug in
    # Packmol + Gromacs post-processing in a modular way.
    #
    # If you want to fully generalize the topology step, you can create
    # another backend module (e.g., openff_backend.py) and swap it here.

    # Build condensed-phase box (engine-agnostic)
    build_box_with_packmol(mol_name, mol_dir)

    # Gromacs-specific: mdp / topology / Slurm script
    copy_mdp_templates(mol_dir)
    prepare_gromacs_topology(mol_name, mol_dir)
    slurm_path = write_slurm_script(mol_name, mol_dir)

    subprocess.run(["sbatch", os.path.basename(slurm_path)], cwd=mol_dir, check=True)


def main() -> None:
    os.makedirs(WORK_DIR, exist_ok=True)
    logger.info(">>> Modular AutoMD pipeline daemon started.")

    while True:
        xyz_files = glob.glob(os.path.join(XYZ_DIR, "*.xyz"))
        current_jobs = get_running_jobs_count()
        slots_available = MAX_CONCURRENT_JOBS - current_jobs

        logger.info("Queue: %s/%s. Slots: %s", current_jobs, MAX_CONCURRENT_JOBS, slots_available)

        if slots_available <= 0:
            time.sleep(CHECK_INTERVAL)
            continue

        submitted_count = 0

        for xyz_file in xyz_files:
            if submitted_count >= slots_available:
                break

            mol_name = os.path.splitext(os.path.basename(xyz_file))[0]
            mol_dir = os.path.join(WORK_DIR, mol_name)
            flag_file = os.path.join(mol_dir, "SUBMITTED.flag")
            error_file = os.path.join(mol_dir, "ERROR.flag")

            if os.path.exists(flag_file) or os.path.exists(error_file):
                continue

            try:
                os.makedirs(mol_dir, exist_ok=True)
                logger.info("Processing %s ...", mol_name)

                submit_gromacs_job(mol_name, mol_dir)

                with open(flag_file, "w", encoding="utf-8") as f:
                    f.write(f"Submitted: {time.ctime()}")

                submitted_count += 1
                logger.info("--> Submitted %s", mol_name)

            except Exception as exc:
                logger.error("Error on %s: %s", mol_name, str(exc))
                os.makedirs(mol_dir, exist_ok=True)
                with open(error_file, "w", encoding="utf-8") as f:
                    f.write(str(exc))

        time.sleep(CHECK_INTERVAL)


if __name__ == "__main__":
    main()

