import os
import time
import subprocess
import glob
from concurrent.futures import ThreadPoolExecutor

# ================= Configuration =================
# Hardware: 128 Cores
# Same concurrent slots for SP calculation
MAX_CONCURRENT_JOBS = 6

# Paths (Pointing to Step 4 folders)
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)
INPUT_DIR = os.path.join(PROJECT_ROOT, 'data_out', 'step4_single_point', 'inputs')
LOG_DIR = os.path.join(INPUT_DIR, 'logs')
# =================================================

def run_gaussian_task(gjf_path):
    file_name = os.path.basename(gjf_path)
    mol_id = os.path.splitext(file_name)[0]
    log_file = os.path.join(LOG_DIR, f"{mol_id}.log")
    
    if os.path.exists(log_file):
        try:
            with open(log_file, 'rb') as f:
                f.seek(0, 2)
                if f.tell() > 500:
                    f.seek(-500, 2)
                    if "Normal termination" in f.read().decode('utf-8', errors='ignore'):
                        print(f"[{mol_id}] Completed (Skipping)")
                        return
        except: pass

    print(f"[{mol_id}] Starting SP...")
    start_time = time.time()
    
    work_dir = os.path.dirname(gjf_path)
    cmd = f"g16 < {file_name} > {log_file}"
    
    try:
        subprocess.run(cmd, shell=True, cwd=work_dir, check=True)
        duration = (time.time() - start_time) / 60
        print(f"[{mol_id}] Done ✓ ({duration:.1f} min)")
    except subprocess.CalledProcessError:
        print(f"[{mol_id}] Failed ✗")
    except Exception as e:
        print(f"[{mol_id}] Error: {e}")

def main():
    if not os.path.exists(INPUT_DIR):
        print(f"[Error] Input dir not found: {INPUT_DIR}")
        return

    os.makedirs(LOG_DIR, exist_ok=True)
    gjf_files = sorted(glob.glob(os.path.join(INPUT_DIR, "*.gjf")))
    
    if not gjf_files:
        print("No .gjf files found.")
        return

    print(f"--- Single Point Scheduler ---")
    print(f"Tasks: {len(gjf_files)}")
    print(f"Concurrent Slots: {MAX_CONCURRENT_JOBS}")
    
    with ThreadPoolExecutor(max_workers=MAX_CONCURRENT_JOBS) as executor:
        executor.map(run_gaussian_task, gjf_files)

if __name__ == "__main__":
    main()