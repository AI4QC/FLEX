import os
import subprocess
import glob
import pandas as pd
import sys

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
        cmd_formchk = f"{FORMCHK_CMD} {chk_path} {fchk_path}"
        try:
            subprocess.run(cmd_formchk, shell=True, check=True, stdout=subprocess.DEVNULL)
        except subprocess.CalledProcessError:
            print(f"[{mol_id}] Formchk failed.")
            return None

    # --- 2. Multiwfn Calculation ---
    # We want "Quantitative analysis of molecular surface" (Function 12)
    # Then option 0 (Start analysis)
    # Then q (Exit)
    # Input stream: 12 \n 0 \n q \n
    
    # Check if already done
    if os.path.exists(log_path):
        # simple check
        if os.path.getsize(log_path) > 100:
            return parse_multiwfn_log(mol_id, log_path)

    # Prepare input for Multiwfn
    # 12: Quantitative analysis of molecular surface
    # 0:  Start analysis (using default density and ESP)
    # q:  Exit
    multiwfn_input = "12\n0\nq\n"
    
    cmd_multiwfn = f"{MULTIWFN_CMD} {fchk_path}"
    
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
    """Extract ESP Min/Max and Dipole from log"""
    data = {
        'ID': mol_id,
        'ESP_Max_kcal': None,
        'ESP_Min_kcal': None,
        'ESP_Var_kcal2': None, # Variance
        'Dipole_Debye': None,
        'Volume_Ang3': None
    }
    
    try:
        with open(log_path, 'r', encoding='utf-8', errors='ignore') as f:
            lines = f.readlines()
            
        for line in lines:
            line = line.strip()
            # ESP stats: "Overall surface area: ... "
            # We look for specific keywords
            
            # Example Output Lines in Multiwfn:
            # "Maximum value:     12.345 kcal/mol"
            # "Minimum value:    -12.345 kcal/mol"
            # "Variance (sigma^2):    34.567 (kcal/mol)^2"
            # "Volume:   123.456 Bohr^3" -> Need convert to Ang^3? 
            # Multiwfn usually outputs Volume in Bohr^3 and Ang^3
            
            if "Maximum value:" in line and "kcal/mol" in line:
                parts = line.split()
                data['ESP_Max_kcal'] = float(parts[2])
            elif "Minimum value:" in line and "kcal/mol" in line:
                parts = line.split()
                data['ESP_Min_kcal'] = float(parts[2])
            elif "Variance (sigma^2):" in line:
                parts = line.split()
                data['ESP_Var_kcal2'] = float(parts[2])
            elif "Volume:" in line and "Angstrom^3" in line:
                # "Volume:   1034.12345 Bohr^3  (  153.23456 Angstrom^3 )"
                # Need to be careful with parsing
                try:
                    # Extract text inside parenthesis
                    vol_part = line.split('(')[1].split('Angstrom')[0]
                    data['Volume_Ang3'] = float(vol_part)
                except: pass
            
            # Dipole is often calculated at the beginning or accessible via other functions
            # But Function 12 doesn't always print total Dipole. 
            # Usually we get Dipole from Gaussian Logs (Step 4), not Multiwfn surface analysis.
            # So we will skip Dipole here and get it from Gaussian logs later.

    except Exception as e:
        print(f"[{mol_id}] Parse Error: {e}")
        return None
        
    print(f"[{mol_id}] Analyzed ✓")
    return data

def main():
    if not os.path.exists(INPUT_CHK_DIR):
        print(f"Input dir not found: {INPUT_CHK_DIR}")
        print("Please run Step 4 first.")
        return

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