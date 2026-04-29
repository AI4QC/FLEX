import os
import subprocess
import shutil
import glob
import time
import pandas as pd
import sys

# ================= Configuration =================
# 1. Parallel Cores (Adjust based on server)
# Note: Crest calls xTB (native parallel). Reduce this if running multiple scripts.
# Set to 4 or 8 for single script runs.
N_CORES = 4 

# 2. Dynamic Path Resolution
# Get script directory (.../Project/script)
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
# Get project root (.../Project)
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)

# 3. Input Path (From Step 1 output)
INPUT_XYZ_DIR = os.path.join(PROJECT_ROOT, 'data_out', 'step1_structure_validation', 'xyz_files')

# 4. Output Path (New folder for Step 2)
OUTPUT_ROOT = os.path.join(PROJECT_ROOT, 'data_out', 'step2_conformers')
OUTPUT_XYZ_DIR = os.path.join(OUTPUT_ROOT, 'optimized_structures') # Store final optimized conformers
LOG_DIR = os.path.join(OUTPUT_ROOT, 'logs')                      # Store calculation logs

# Debug: Set integer (e.g., 5) to run limit; None for all
DEBUG_LIMIT = None
# ===========================================

CREST_OUTPUT_CANDIDATES = [
    "crest_best.xyz",
    "crestopt.xyz",
    "crest_opt.xyz",
    "crestodt.xyz",
]

def find_crest_output(temp_work_dir):
    """Return a usable CREST optimized geometry file from different CREST versions."""
    for filename in CREST_OUTPUT_CANDIDATES:
        path = os.path.join(temp_work_dir, filename)
        if os.path.exists(path) and os.path.getsize(path) > 0:
            return path
    for path in sorted(glob.glob(os.path.join(temp_work_dir, "crest*.xyz"))):
        if os.path.getsize(path) > 0:
            return path
    return None

def run_crest(mol_id, input_xyz_path, temp_work_dir):
    """
    Run Crest in temporary directory
    """
    # Record current dir to switch back later
    original_cwd = os.getcwd()
    
    # Switch to temp dir
    os.chdir(temp_work_dir)
    
    # Copy input as input.xyz
    shutil.copy(input_xyz_path, "input.xyz")
    
    start_time = time.time()
    
    # Construct command
    # --gfn2: Use GFN2-xTB (Good for fluorinated systems)
    # -opt normal: Optimization level
    # -T: Specify threads
    cmd = [
        "crest", "input.xyz", 
        "--gfn2", 
        "-opt", "normal", 
        "-T", str(N_CORES)
    ]
    
    log_file = f"{mol_id}_crest.log"
    
    try:
        with open(log_file, "w") as f_out:
            # Execute command, redirect output to log
            subprocess.run(cmd, stdout=f_out, stderr=subprocess.STDOUT, check=True)
        status = "Success"
    except subprocess.CalledProcessError:
        status = "Failed (Crest Error)"
    except FileNotFoundError:
        status = "Failed (Crest Not Found)"
    except Exception as e:
        status = f"Error: {str(e)}"
        
    duration = time.time() - start_time
    
    # CREST output filename depends on version and run mode.
    best_conf_path = find_crest_output(temp_work_dir)
    if status == "Success" and best_conf_path is None:
        status = "Failed (No Output)"
        
    os.chdir(original_cwd)
    return status, duration, os.path.join(temp_work_dir, log_file), best_conf_path

def main():
    # 1. Check Input
    if not os.path.exists(INPUT_XYZ_DIR):
        print(f"[Error] Input directory does not exist: {INPUT_XYZ_DIR}")
        print("Please run Step 1 first to generate structure files.")
        sys.exit(1)

    # 2. Create Output Dirs
    os.makedirs(OUTPUT_ROOT, exist_ok=True)
    os.makedirs(OUTPUT_XYZ_DIR, exist_ok=True)
    os.makedirs(LOG_DIR, exist_ok=True)

    # 3. Get Task List
    xyz_files = sorted(glob.glob(os.path.join(INPUT_XYZ_DIR, "*.xyz")))
    total_files = len(xyz_files)
    
    if total_files == 0:
        print("[Error] Input directory is empty; no .xyz files were found.")
        sys.exit(1)

    if DEBUG_LIMIT:
        xyz_files = xyz_files[:DEBUG_LIMIT]
        print(f"!!! Debug mode: processing only the first {DEBUG_LIMIT} molecules !!!")

    print("--- Starting CREST conformer search ---")
    print(f"Input directory: {INPUT_XYZ_DIR}")
    print(f"Output directory: {OUTPUT_XYZ_DIR}")
    print(f"Total tasks: {len(xyz_files)}")
    print(f"Parallel cores: {N_CORES}\n")

    results = []
    
    # 4. Processing Loop
    for i, xyz_path in enumerate(xyz_files):
        mol_id = os.path.splitext(os.path.basename(xyz_path))[0]
        
        # Define final target path
        final_xyz_target = os.path.join(OUTPUT_XYZ_DIR, f"{mol_id}_opt.xyz")
        
        print(f"[{i+1}/{len(xyz_files)}] {mol_id} ... ", end="", flush=True)
        
        # Resume capability: Skip if target exists
        if os.path.exists(final_xyz_target):
            print("Skipped (already completed)")
            results.append({'ID': mol_id, 'Status': 'Skipped', 'Time_s': 0})
            continue

        # Create temp work dir inside output
        temp_work_dir = os.path.join(OUTPUT_ROOT, "temp_work", mol_id)
        if not os.path.exists(temp_work_dir):
            os.makedirs(temp_work_dir)

        # === Run Core Task ===
        status, duration, log_path, crest_output_path = run_crest(mol_id, xyz_path, temp_work_dir)
        
        # === Post-processing ===
        if status == "Success":
            # Copy best conformer to target dir
            shutil.copy(crest_output_path, final_xyz_target)
            print(f"Completed ({duration:.1f}s)")
        else:
            print(f"{status}")

        # Save log to logs dir
        if os.path.exists(log_path):
            shutil.copy(log_path, os.path.join(LOG_DIR, f"{mol_id}.log"))

        # Cleanup temp dir (Save space)
        # Note: To debug failures, modify to only delete on success
        if status == "Success":
            try:
                shutil.rmtree(temp_work_dir)
            except:
                pass # Ignore deletion errors

        results.append({
            'ID': mol_id, 
            'Status': status, 
            'Time_s': round(duration, 2)
        })

    # 5. Save Summary
    df_res = pd.DataFrame(results)
    summary_csv = os.path.join(OUTPUT_ROOT, "step2_summary.csv")
    df_res.to_csv(summary_csv, index=False)
    
    print("\n=== All tasks complete ===")
    print(f"Summary table: {summary_csv}")
    print(f"Optimized conformers: {OUTPUT_XYZ_DIR}")

if __name__ == "__main__":
    main()
