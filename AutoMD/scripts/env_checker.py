# script/env_checker.py
import subprocess
import sys
from config import logger, GMX_MODULE

class EnvironmentChecker:
    @staticmethod
    def check_command(cmd_list, tool_name, shell=False):
        """Executes a command to verify if a specific tool is accessible."""
        try:
            if shell:
                subprocess.run(cmd_list, shell=True, executable="/bin/bash", 
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
            else:
                subprocess.run(cmd_list, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
            return True
        except Exception:
            return False

    @classmethod
    def run_checks(cls):
        """Runs all necessary dependency checks before starting the pipeline."""
        logger.info(">>> Checking System Dependencies...")
        all_passed = True
        
        # 1. Essential pre-processing tools
        tools = {
            "antechamber":["antechamber", "-L"],
            "acpype": ["acpype", "-h"],
            "obabel":["obabel", "-H"]
        }
        
        for name, cmd in tools.items():
            if cls.check_command(cmd, name):
                logger.info(f"  [√] {name} is ready.")
            else:
                logger.error(f"  [X] {name} is MISSING or failing.")
                all_passed = False
            
        # 2. Dynamic GROMACS check (Warning only, as it's loaded via HPC modules)
        gmx_cmd = f"{GMX_MODULE} && gmx_mpi -h"
        if cls.check_command(gmx_cmd, "gmx_mpi", shell=True):
            logger.info(f"  [√] GROMACS ({GMX_MODULE}) is accessible on login node.")
        else:
            logger.warning(f"[!] GROMACS not directly found on login node. Assuming it will be available via '{GMX_MODULE}' on compute nodes.")
        
        if not all_passed:
            logger.error("Environment check failed. Please ensure your Conda environment is active and dependencies are installed.")
            sys.exit(1)