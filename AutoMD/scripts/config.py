# script/config.py
import os
import sys
import logging
from pathlib import Path

# ==========================================
# GLOBAL CONFIGURATION
# ==========================================
NUM_MOLS = 500
TARGET_DENSITY = 0.85  # g/cm3
MAX_CONCURRENT_JOBS = 90  # SLURM queue limit
GMX_MODULE = "spack load gromacs@2024.1"
DEFAULT_POLL_INTERVAL = 60  # seconds

# Directory Setup
# Use file location instead of current working directory to keep paths stable.
BASE_DIR = Path(__file__).resolve().parent.parent
INPUT_DIR = BASE_DIR / "input"
WORK_DIR = BASE_DIR / "work_dir"
OUTPUT_DIR = BASE_DIR / "output"
SKIP_LIST_FILE = INPUT_DIR / "skip_molecules.txt"
PIPELINE_STATE_FILE = OUTPUT_DIR / "pipeline_state.json"
FAILED_REPORT_FILE = OUTPUT_DIR / "Failed_Results.csv"

# Auto-create directories
for d in [INPUT_DIR, WORK_DIR, OUTPUT_DIR]:
    d.mkdir(parents=True, exist_ok=True)

# Logging Setup
log_file = OUTPUT_DIR / "pipeline_monitor.log"
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[logging.FileHandler(log_file), logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger("AutoMD")
