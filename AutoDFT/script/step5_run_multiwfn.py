import os
import subprocess
import glob
import pandas as pd
import sys
import shutil
import re

# ================= Configuration =================
# Concurrency: Multiwfn is fast, but single-threaded per task.
# We can run many in parallel.
MAX_CONCURRENT_JOBS = 16 

# Paths
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)

# Input: Step 4 output folder (where .chk files are)
# Note: By default Gaussian generates .chk in the script running dir 
# or specific dir defined in the GJF. 
# Our Step 4 script named them "{mol_id}_sp.chk" inside the input folder.
INPUT_CHK_DIR = os.path.join(PROJECT_ROOT, 'data_out', 'step4_single_point', 'inputs')

# Output
OUTPUT_DIR = os.path.join(PROJECT_ROOT, 'data_out', 'step5_wavefunction')
LOG_DIR = os.path.join(OUTPUT_DIR, 'logs')

# Multiwfn executable path (Change this if it's not in your $PATH)
# If you added it to ~/.bashrc, simply "Multiwfn" is fine.
MULTIWFN_CMD = "Multiwfn" 
FORMCHK_CMD = "formchk"
# =================================================


def resolve_executable(cmd_name, fallback_path=None):
    """Resolve an executable from PATH first, then an optional fallback path."""
    found = shutil.which(cmd_name)
    if found:
        return found

    if fallback_path and os.path.exists(fallback_path) and os.access(fallback_path, os.X_OK):
        return fallback_path

    return None


def prepare_runtime_environment():
    """
    Make step5 more robust on cluster login nodes:
    - Prefer executables already available in PATH
    - Fall back to the bundled Multiwfn directory under project root
    """
    multiwfn_fallback = os.path.join(PROJECT_ROOT, "Multiwfn_3.8_dev_bin_Linux", "Multiwfn")
    multiwfn_cmd = resolve_executable("Multiwfn", multiwfn_fallback)
    formchk_cmd = resolve_executable("formchk")

    if not multiwfn_cmd:
        print("[Error] Multiwfn executable not found.")
        print(f"Checked PATH and fallback: {multiwfn_fallback}")
        print("Please load the environment or ensure Multiwfn is executable.")
        return None, None

    if not formchk_cmd:
        print("[Error] formchk executable not found.")
        print("Please load the Gaussian environment, e.g. source ~/yeesuan/software/g16/g16.sh")
        return None, None

    multiwfn_dir = os.path.dirname(multiwfn_cmd)
    current_path = os.environ.get("PATH", "")
    if multiwfn_dir and multiwfn_dir not in current_path.split(os.pathsep):
        os.environ["PATH"] = multiwfn_dir + os.pathsep + current_path

    return multiwfn_cmd, formchk_cmd

def run_analysis(chk_path):
    """
    1. Convert chk -> fchk
    2. Run Multiwfn Surface Analysis
    3. Parse results
    """
    file_name = os.path.basename(chk_path)
    mol_id = file_name.replace('_sp.chk', '').replace('.chk', '')
    
    # Define paths
    fchk_path = os.path.join(OUTPUT_DIR, f"{mol_id}.fchk")
    log_path = os.path.join(LOG_DIR, f"{mol_id}_esp.txt")
    
    # --- 1. Formchk (Chk -> Fchk) ---
    if not os.path.exists(fchk_path):
        # print(f"[{mol_id}] Converting to Fchk...")
        cmd_formchk = f"\"{FORMCHK_CMD}\" \"{chk_path}\" \"{fchk_path}\""
        try:
            subprocess.run(cmd_formchk, shell=True, check=True, stdout=subprocess.DEVNULL)
        except subprocess.CalledProcessError:
            print(f"[{mol_id}] Formchk failed.")
            return None

    # --- 2. Multiwfn Calculation ---
    # We want "Quantitative analysis of molecular surface" (Function 12)
    # Then option 0 (Start analysis)
    # After surface analysis finishes, Multiwfn enters a post-processing menu.
    # We should return to upper level first, then exit gracefully.
    
    # Check if already done
    if os.path.exists(log_path):
        if os.path.getsize(log_path) > 100:
            parsed = parse_multiwfn_log(mol_id, log_path)
            if is_valid_multiwfn_result(parsed):
                return parsed
            print(f"[{mol_id}] Existing ESP log is incomplete. Re-running Multiwfn...")

    # Prepare input for Multiwfn
    # 12: Quantitative analysis of molecular surface
    # 0:  Start analysis (using default density and ESP)
    # -1: Return to upper level from post-processing menu
    # q:  Exit program gracefully
    multiwfn_input = "12\n0\n-1\nq\n"
    
    cmd_multiwfn = f"\"{MULTIWFN_CMD}\" \"{fchk_path}\""
    
    try:
        with open(log_path, 'w') as f_log:
            # Run Multiwfn with input piping
            ps = subprocess.Popen(cmd_multiwfn, shell=True, 
                                  stdin=subprocess.PIPE, 
                                  stdout=f_log, 
                                  stderr=subprocess.STDOUT)
            ps.communicate(input=multiwfn_input.encode())
            
    except Exception as e:
        print(f"[{mol_id}] Multiwfn Error: {e}")
        return None
        
    # --- 3. Clean up Fchk (Optional, to save space) ---
    # os.remove(fchk_path) 

    return parse_multiwfn_log(mol_id, log_path)

def parse_multiwfn_log(mol_id, log_path):
    """Extract ESP summary fields from a Multiwfn surface-analysis log."""
    data = {
        'molecule_id': mol_id,
        'esp_max_kcal_mol': None,
        'esp_min_kcal_mol': None,
        'esp_variance_kcal2_mol2': None,
        'volume_ang3': None,
        'multiwfn_log_path': log_path,
    }
    
    try:
        with open(log_path, 'r', encoding='utf-8', errors='ignore') as f:
            lines = f.readlines()
            
        for line in lines:
            line = line.strip()
            # Current Multiwfn output uses:
            # "Minimal value: ..."
            # "Maximal value: ..."
            # "Overall variance (sigma^2_tot): ..."
            # Older variants may use Minimum/Maximum or Variance (sigma^2)

            if ("Minimal value:" in line or "Minimum value:" in line) and ("Maximal value:" in line or "Maximum value:" in line):
                match = re.search(
                    r"(?:Minimal|Minimum)\s+value:\s*(-?\d+\.\d+)\s+kcal/mol\s+"
                    r"(?:Maximal|Maximum)\s+value:\s*(-?\d+\.\d+)\s+kcal/mol",
                    line,
                )
                if match:
                    data['esp_min_kcal_mol'] = float(match.group(1))
                    data['esp_max_kcal_mol'] = float(match.group(2))
                    continue

            if ("Maximal value:" in line or "Maximum value:" in line) and "kcal/mol" in line:
                match = re.search(r"(?:Maximal|Maximum)\s+value:\s*(-?\d+\.\d+)", line)
                if match:
                    data['esp_max_kcal_mol'] = float(match.group(1))
            elif ("Minimal value:" in line or "Minimum value:" in line) and "kcal/mol" in line:
                match = re.search(r"(?:Minimal|Minimum)\s+value:\s*(-?\d+\.\d+)", line)
                if match:
                    data['esp_min_kcal_mol'] = float(match.group(1))
            elif "Overall variance" in line and "kcal/mol" in line:
                match = re.search(r"\(\s*(-?\d+\.\d+)\s+\(kcal/mol\)\^2\)", line)
                if match:
                    data['esp_variance_kcal2_mol2'] = float(match.group(1))
            elif "Variance (sigma^2):" in line:
                match = re.search(r"Variance \(sigma\^2\):\s*(-?\d+\.\d+)", line)
                if match:
                    data['esp_variance_kcal2_mol2'] = float(match.group(1))
            elif "Volume:" in line and "Angstrom^3" in line:
                # "Volume:   1034.12345 Bohr^3  (  153.23456 Angstrom^3 )"
                # Need to be careful with parsing
                try:
                    match = re.search(r"\(\s*(-?\d+\.\d+)\s+Angstrom\^3\s*\)", line)
                    if match:
                        data['volume_ang3'] = float(match.group(1))
                except:
                    pass

    except Exception as e:
        print(f"[{mol_id}] Parse Error: {e}")
        return None
        
    print(f"[{mol_id}] Analyzed ✓")
    return data


def is_valid_multiwfn_result(data):
    if not data:
        return False

    required_fields = [
        "esp_max_kcal_mol",
        "esp_min_kcal_mol",
        "esp_variance_kcal2_mol2",
        "volume_ang3",
    ]
    return all(data.get(field) is not None for field in required_fields)

def main():
    global MULTIWFN_CMD, FORMCHK_CMD

    if not os.path.exists(INPUT_CHK_DIR):
        print(f"Input dir not found: {INPUT_CHK_DIR}")
        print("Please run Step 4 first.")
        return

    multiwfn_cmd, formchk_cmd = prepare_runtime_environment()
    if not multiwfn_cmd or not formchk_cmd:
        return

    MULTIWFN_CMD = multiwfn_cmd
    FORMCHK_CMD = formchk_cmd

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    os.makedirs(LOG_DIR, exist_ok=True)
    
    chk_files = glob.glob(os.path.join(INPUT_CHK_DIR, "*_sp.chk"))
    
    if not chk_files:
        print("No .chk files found in Step 4 output.")
        print("Note: Step 4 script must finish running Gaussian tasks first.")
        return

    print(f"--- Multiwfn ESP Analysis ---")
    print(f"Files to process: {len(chk_files)}")
    print(f"Output Dir: {OUTPUT_DIR}")
    
    results = []
    
    # Simple loop or thread pool
    # Since formchk + multiwfn is fast, simple loop is okay, but pool is better
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(max_workers=MAX_CONCURRENT_JOBS) as executor:
        futures = {executor.submit(run_analysis, p): p for p in chk_files}
        
        for f in futures:
            res = f.result()
            if res:
                results.append(res)
                
    # Save Summary
    if results:
        df = pd.DataFrame(results)
        csv_path = os.path.join(OUTPUT_DIR, "step5_esp_results.csv")
        df.to_csv(csv_path, index=False)
        print(f"\nResults saved to: {csv_path}")
    else:
        print("\nNo results obtained.")

if __name__ == "__main__":
    main()
