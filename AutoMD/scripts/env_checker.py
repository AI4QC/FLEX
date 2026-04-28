import subprocess
import sys

from config import GMX_MODULE, logger


class EnvironmentChecker:
    @staticmethod
    def check_command(cmd_list, tool_name, shell=False):
        """Execute a command to verify whether a specific tool is accessible."""
        try:
            if shell:
                subprocess.run(
                    cmd_list,
                    shell=True,
                    executable="/bin/bash",
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=True,
                )
            else:
                subprocess.run(
                    cmd_list,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=True,
                )
            return True
        except Exception:
            return False

    @classmethod
    def run_checks(cls):
        """Run all dependency checks before starting the pipeline."""
        logger.info(">>> Checking System Dependencies...")
        all_passed = True

        tools = {
            "antechamber": ["antechamber", "-L"],
            "acpype": ["acpype", "-h"],
            "obabel": ["obabel", "-H"],
            "sbatch": ["sbatch", "--help"],
            "squeue": ["squeue", "--help"],
        }

        for name, cmd in tools.items():
            if cls.check_command(cmd, name):
                logger.info(f"  [OK] {name} is ready.")
            else:
                logger.error(f"  [X] {name} is missing or failing.")
                all_passed = False

        gmx_cmd = f"{GMX_MODULE} && gmx_mpi -h"
        if cls.check_command(gmx_cmd, "gmx_mpi", shell=True):
            logger.info(f"  [OK] GROMACS ({GMX_MODULE}) is accessible on login node.")
        else:
            logger.warning(
                f"[!] GROMACS not directly found on login node. Assuming it will be available via '{GMX_MODULE}' on compute nodes."
            )

        if not all_passed:
            logger.error(
                "Environment check failed. Please ensure your Conda environment is active and dependencies are installed."
            )
            sys.exit(1)
