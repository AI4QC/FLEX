import os
import getpass

# Project paths
PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
XYZ_DIR = os.path.join(PROJECT_ROOT, "input_xyz")
TEMPLATE_DIR = os.path.join(PROJECT_ROOT, "templates")
WORK_DIR = os.path.join(PROJECT_ROOT, "work_dir")
LOG_FILE = os.path.join(PROJECT_ROOT, "pipeline_modular.log")

# Job and simulation control
MAX_CONCURRENT_JOBS = 95
CHECK_INTERVAL = 300  # seconds
USER_NAME = getpass.getuser()

# System parameters (still mainly used by Gromacs workflow)
TARGET_TEMP = 298.15
N_MOLECULES = 1500

