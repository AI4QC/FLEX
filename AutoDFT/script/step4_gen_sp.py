import os
import glob
import sys
import re

# ================= Configuration =================
# Hardware: Same as Opt (120 Cores used)
N_PROC = 20
MEM_GB = 32

# Method: High-level Single Point (Def2TZVP)
# Note: Using same functional (B3LYP) and Solvation (SMD)
ROUTE_SECTION = "#p sp b3lyp/def2tzvp em=gd3bj scrf=(smd,solvent=acetonitrile)"

# Paths
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)

# Input: Logs from Step 3 (Opt+Freq)
INPUT_LOG_DIR = os.path.join(PROJECT_ROOT, 'data_out', 'step3_gaussian_inputs', 'opt_freq', 'logs')

# Output: New inputs for Step 4 (SP)
OUTPUT_DIR = os.path.join(PROJECT_ROOT, 'data_out', 'step4_single_point', 'inputs')
# =================================================

def extract_optimized_geometry(log_path):
    """
    Extract the final geometry (Standard Orientation) from a Gaussian log.
    Returns: (charge, multiplicity, coords_string) or None if failed.
    """
    with open(log_path, 'r', encoding='utf-8', errors='ignore') as f:
        content = f.read()

    # 1. Check for normal termination
    if "Normal termination" not in content:
        return None

    lines = content.splitlines()
    charge, mult = 0, 1
    coords = []
    
    # 2. Find Charge and Multiplicity (from the input echo or summary)
    # Looking for "Charge =  0 Multiplicity = 1"
    for line in lines:
        if "Charge =" in line and "Multiplicity =" in line:
            parts = line.split()
            try:
                charge_idx = parts.index("Charge") + 2
                mult_idx = parts.index("Multiplicity") + 2
                charge = int(parts[charge_idx])
                mult = int(parts[mult_idx])
                break # Found initial charge/mult
            except:
                pass

    # 3. Find the LAST "Standard orientation" table
    # Gaussian logs have multiple orientation tables; we need the last one before termination.
    orientation_indices = [i for i, line in enumerate(lines) if "Standard orientation:" in line]
    
    if not orientation_indices:
        return None

    last_idx = orientation_indices[-1]
    
    # Skip header (approx 5 lines) to get to data
    # Header looks like:
    #  Center     Atomic      Atomic             Coordinates (Angstroms)
    #  Number     Number       Type             X           Y           Z
    #  ---------------------------------------------------------------------
    start_data = last_idx + 5
    
    for i in range(start_data, len(lines)):
        line = lines[i].strip()
        if line.startswith("---"): # End of table
            break
        
        parts = line.split()
        if len(parts) >= 6:
            # Gaussian Standard Orientation format:
            # CenterNum, AtomicNum, AtomicType, X, Y, Z
            atom_num = int(parts[1])
            x = float(parts[3])
            y = float(parts[4])
            z = float(parts[5])
            
            # Convert AtomicNum back to symbol is optional, but Gaussian accepts AtomicNum in Input
            # We will use Atomic Number directly in the coordinate block
            coords.append(f"{atom_num} {x:.8f} {y:.8f} {z:.8f}")

    if not coords:
        return None
        
    return charge, mult, "\n".join(coords)

def generate_gjf(mol_id, charge, mult, coords, output_path):
    """Write SP input file."""
    content = f"""%nprocshared={N_PROC}
%mem={MEM_GB}GB
%chk={mol_id}_sp.chk
{ROUTE_SECTION}

{mol_id} Single Point Energy (Def2TZVP)

{charge} {mult}
{coords}

"""
    with open(output_path, 'w') as f:
        f.write(content)

def main():
    if not os.path.exists(INPUT_LOG_DIR):
        print(f"[Error] Log directory not found: {INPUT_LOG_DIR}")
        print("Run Step 3 first.")
        sys.exit(1)

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    
    log_files = glob.glob(os.path.join(INPUT_LOG_DIR, "*.log"))
    
    if not log_files:
        print("[Warning] No log files found.")
        sys.exit(0)

    print(f"Scanning {len(log_files)} logs from Step 3...")
    
    success_count = 0
    fail_count = 0
    
    for log_file in log_files:
        mol_id = os.path.splitext(os.path.basename(log_file))[0]
        
        # Extract Geometry
        result = extract_optimized_geometry(log_file)
        
        if result:
            charge, mult, coords = result
            
            # Generate SP Input
            out_path = os.path.join(OUTPUT_DIR, f"{mol_id}.gjf")
            generate_gjf(mol_id, charge, mult, coords, out_path)
            success_count += 1
        else:
            # print(f"[Skip] {mol_id} (Not converged or failed)")
            fail_count += 1

    print(f"\n=== Done ===")
    print(f"Generated SP inputs: {success_count}")
    print(f"Skipped (Failed Opt): {fail_count}")
    print(f"Output Directory: {OUTPUT_DIR}")

if __name__ == "__main__":
    main()