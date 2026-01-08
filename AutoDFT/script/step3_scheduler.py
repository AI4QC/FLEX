import os
import time
import subprocess
import glob
from concurrent.futures import ThreadPoolExecutor

# ================= Configuration =================
# Concurrency: 6 jobs running simultaneously
# Total usage: 6 * 16 cores = 96 cores
MAX_CONCURRENT_JOBS = 6

# Paths
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)
INPUT_DIR = os.path.join(PROJECT_ROOT, 'data_out', 'step3_gaussian_inputs', 'opt_freq')
LOG_DIR = os.path.join(INPUT_DIR, 'logs')
# =================================================

def run_gaussian_task(gjf_path):
    """Execute a single Gaussian task."""
    file_name = os.path.basename(gjf_path)
    mol_id = os.path.splitext(file_name)[0]
    log_file = os.path.join(LOG_DIR, f"{mol_id}.log")
    
    # 1. Check if already finished (Resume capability)
    if os.path.exists(log_file):
        try:
            with open(log_file, 'rb') as f:
                f.seek(0, 2)
                if f.tell() > 500:
                    f.seek(-500, 2)
                    tail = f.read().decode('utf-8', errors='ignore')
                    if "Normal termination" in tail:
                        print(f"[{mol_id}] Completed (Skipping)")
                        return
        except:
            pass 

    print(f"[{mol_id}] Starting...")
    start_time = time.time()
    
    # 2. Run Command
    # Run inside INPUT_DIR to ensure .chk files are created there
    work_dir = os.path.dirname(gjf_path)
    cmd = f"g16 < {file_name} > {log_file}"
    
    try:
        subprocess.run(cmd, shell=True, cwd=work_dir, check=True)
        duration = (time.time() - start_time) / 60
        print(f"[{mol_id}] Done ✓ ({duration:.1f} min)")
    except subprocess.CalledProcessError:
        print(f"[{mol_id}] Failed ✗ (g16 Error)")
    except Exception as e:
        print(f"[{mol_id}] Error: {e}")

def main():
    if not os.path.exists(INPUT_DIR):
        print(f"[Error] Input directory not found: {INPUT_DIR}")
        return

    os.makedirs(LOG_DIR, exist_ok=True)

    gjf_files = sorted(glob.glob(os.path.join(INPUT_DIR, "*.gjf")))
    total_tasks = len(gjf_files)
    
    if total_tasks == 0:
        print("No .gjf files found.")
        return

    print(f"--- Gaussian Scheduler ---")
    print(f"Tasks: {total_tasks}")
    print(f"Concurrent Slots: {MAX_CONCURRENT_JOBS}")
    print(f"Log Dir: {LOG_DIR}")
    print(f"--------------------------")

    # Start Worker Pool
    with ThreadPoolExecutor(max_workers=MAX_CONCURRENT_JOBS) as executor:
        executor.map(run_gaussian_task, gjf_files)

    print("\nAll tasks completed.")

if __name__ == "__main__":
    main()