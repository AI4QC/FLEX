import pandas as pd
from rdkit import Chem
from rdkit.Chem import AllChem
from rdkit.Chem.rdMolDescriptors import CalcMolFormula
import os
import sys

# ================= Configuration =================
# Get absolute path of current script
SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
# Assumed Directory Structure:
# Project_Root/
#   input_data/
#   script/ (Script location)
#   data_out/

# Go up one level to Project Root
PROJECT_ROOT = os.path.dirname(SCRIPT_DIR)

# Input file path
INPUT_FILE = os.path.join(PROJECT_ROOT, 'input_data', 'fluorinated_electrolytes_clean.csv')

# Output folder name (Step 1 specific)
OUTPUT_SUBFOLDER = 'step1_structure_validation'
OUTPUT_DIR = os.path.join(PROJECT_ROOT, 'data_out', OUTPUT_SUBFOLDER)
XYZ_DIR = os.path.join(OUTPUT_DIR, 'xyz_files')

# ===========================================

def main():
    # 1. Check if input file exists
    if not os.path.exists(INPUT_FILE):
        print(f"[Error] Input file not found: {INPUT_FILE}")
        print("Please check the file path or file name.")
        sys.exit(1)

    # 2. Create output directories
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    os.makedirs(XYZ_DIR, exist_ok=True)
    
    print("--- Starting preprocessing ---")
    print(f"Input file: {INPUT_FILE}")
    print(f"Output directory: {OUTPUT_DIR}")

    # 3. Load data
    df = pd.read_csv(INPUT_FILE)
    
    valid_data = []
    failed_data = []
    
    total_mols = len(df)
    print(f"Found {total_mols} molecule records. Starting standardization and 3D generation...\n")

    for index, row in df.iterrows():
        # Get basic info
        name = row.get('molecule_name', f'Unknown_{index}')
        smiles = row.get('smiles', '')
        # Set empty string if formula column missing
        original_formula = row.get('formula', '') 
        
        # Progress bar
        if (index + 1) % 10 == 0:
            print(f"Progress: {index + 1}/{total_mols} ...")

        # --- A. Parse SMILES ---
        mol = Chem.MolFromSmiles(smiles)
        if mol is None:
            failed_data.append({'name': name, 'smiles': smiles, 'reason': 'Invalid SMILES'})
            continue

        # --- B. Clean & Add Hydrogens ---
        try:
            mol = Chem.AddHs(mol)
        except Exception as e:
            failed_data.append({'name': name, 'smiles': smiles, 'reason': f'AddHs Failed: {str(e)}'})
            continue

        # --- C. Validate Formula (Check Hallucinations) ---
        rdkit_formula = CalcMolFormula(mol)
        
        is_formula_match = False
        if original_formula:
            clean_orig = str(original_formula).strip()
            clean_rdkit = rdkit_formula
            is_formula_match = (clean_orig == clean_rdkit)
        else:
            is_formula_match = None 

        # --- D. Get Formal Charge ---
        charge = Chem.GetFormalCharge(mol)

        # --- E. Generate 3D Conformer (Embedding) ---
        # Use ETKDGv3 algorithm
        params = AllChem.ETKDGv3()
        params.useRandomCoords = True # Increase success rate
        # Removed maxAttempts to avoid AttributeError
        
        embed_res = AllChem.EmbedMolecule(mol, params)
        
        if embed_res == -1:
            # Fallback to random coords if standard fails
            embed_res = AllChem.EmbedMolecule(mol, useRandomCoords=True)
        
        if embed_res == -1:
            failed_data.append({'name': name, 'smiles': smiles, 'reason': '3D Embedding Failed'})
            continue
        
        # Preliminary optimization using MMFF94 force field
        try:
            AllChem.MMFFOptimizeMolecule(mol)
        except:
            pass 

        # --- F. Save Data ---
        mol_id = f"mol_{index:04d}"
        canon_smiles = Chem.MolToSmiles(Chem.RemoveHs(mol))
        
        xyz_block = Chem.MolToXYZBlock(mol)
        xyz_filename = f"{mol_id}.xyz"
        xyz_path = os.path.join(XYZ_DIR, xyz_filename)
        
        with open(xyz_path, "w") as f:
            f.write(xyz_block)

        valid_data.append({
            'ID': mol_id,
            'Name': name,
            'Original_SMILES': smiles,
            'Canonical_SMILES': canon_smiles,
            'Charge': charge,
            'Formula_Original': original_formula,
            'Formula_RDKit': rdkit_formula,
            'Formula_Match': is_formula_match,
            'XYZ_File': xyz_filename,
            'Status': 'Step1_Pass'
        })

    # 4. Aggregate Output
    df_valid = pd.DataFrame(valid_data)
    df_failed = pd.DataFrame(failed_data)

    output_csv = os.path.join(OUTPUT_DIR, 'step1_valid_molecules.csv')
    df_valid.to_csv(output_csv, index=False)
    
    if not df_failed.empty:
        failed_csv = os.path.join(OUTPUT_DIR, 'step1_failed_molecules.csv')
        df_failed.to_csv(failed_csv, index=False)

    print("\n=== Preprocessing complete ===")
    print(f"Successful: {len(df_valid)}")
    print(f"Failed: {len(df_failed)}")
    print(f"XYZ structure files saved to: {XYZ_DIR}")
    print(f"Cleaned table saved to: {output_csv}")

    if not df_valid.empty:
        mismatch_count = len(df_valid[df_valid['Formula_Match'] == False])
        if mismatch_count > 0:
            print(f"\n[Warning] {mismatch_count} molecules have formula mismatches. Check the 'Formula_Match' column in the generated CSV.")

if __name__ == "__main__":
    main()
