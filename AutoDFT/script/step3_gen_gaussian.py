import os
import pandas as pd
import sys

# ================= Configuration =================
# Hardware: 128 Cores, 256GB RAM
# Strategy: 6 concurrent jobs * 16 cores = 96 cores used (32 left for OS)
N_PROC = 16         
MEM_GB = 32         

# Method: Opt+Freq / B3LYP / 6-311+G(d,p) / GD3BJ / SMD(Acetonitrile)
ROUTE_SECTION = "#p opt freq b3lyp/6-311+g(d,p) em=gd3bj scrf=(smd,solvent=acetonitrile)"

# Paths
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)

STEP1_CSV = os.path.join(PROJECT_ROOT, 'data_out', 'step1_structure_validation', 'step1_valid_molecules.csv')
INPUT_XYZ_DIR = os.path.join(PROJECT_ROOT, 'data_out', 'step2_conformers', 'optimized_structures')
OUTPUT_DIR = os.path.join(PROJECT_ROOT, 'data_out', 'step3_gaussian_inputs', 'opt_freq')
# =================================================

def read_xyz_coords(filepath):
    """Skip header lines and return coordinates."""
    with open(filepath, 'r') as f:
        lines = f.readlines()
    return "".join(lines[2:]) if len(lines) >= 3 else ""

def generate_gjf(mol_id, charge, multiplicity, coords, output_path):
    """Write standard Gaussian input file."""
    content = f"""%nprocshared={N_PROC}
%mem={MEM_GB}GB
%chk={mol_id}.chk
{ROUTE_SECTION}

{mol_id} Opt+Freq

{charge} {multiplicity}
{coords}

"""
    with open(output_path, 'w') as f:
        f.write(content)

def main():
    # 1. Check inputs
    if not os.path.exists(STEP1_CSV) or not os.path.exists(INPUT_XYZ_DIR):
        print(f"[Error] Missing input files in data_out/")
        sys.exit(1)

    os.makedirs(OUTPUT_DIR, exist_ok=True)
    
    # 2. Load charge info
    print("Loading charge data...")
    try:
        df = pd.read_csv(STEP1_CSV)
        df['ID'] = df['ID'].astype(str)
        id_to_charge = dict(zip(df['ID'], df['Charge']))
    except Exception as e:
        print(f"[Error] Failed to read CSV: {e}")
        sys.exit(1)

    # 3. List XYZ files
    # Matches "mol_xxxx.xyz" or "mol_xxxx_opt.xyz"
    all_files = os.listdir(INPUT_XYZ_DIR)
    xyz_files = [f for f in all_files if f.endswith('.xyz')]
    
    if not xyz_files:
        print("[Warning] No XYZ files found in Step 2 output.")
        sys.exit(0)

    print(f"Found {len(xyz_files)} structures. Generating inputs...")
    print(f"Config: {N_PROC} Cores / {MEM_GB} GB Mem per job")

    count = 0
    skipped = 0
    
    for xyz_file in xyz_files:
        # Parse ID
        mol_id = xyz_file.replace('_opt.xyz', '').replace('.xyz', '')
        
        # Validation
        if mol_id not in id_to_charge:
            skipped += 1
            continue
        
        charge = int(id_to_charge[mol_id])
        multiplicity = 1  # Default singlet
        
        # Read coords
        coords = read_xyz_coords(os.path.join(INPUT_XYZ_DIR, xyz_file))
        if not coords:
            skipped += 1
            continue

        # Write GJF
        out_path = os.path.join(OUTPUT_DIR, f"{mol_id}.gjf")
        generate_gjf(mol_id, charge, multiplicity, coords, out_path)
        count += 1

    print(f"\n=== Done ===")
    print(f"Generated: {count}")
    print(f"Skipped: {skipped}")
    print(f"Output: {OUTPUT_DIR}")

if __name__ == "__main__":
    main()