import json
import pandas as pd
import pubchempy as pcp
import requests  # Added for OPSIN and CIR API calls to supplement PubChem lookups
from rdkit import Chem
from rdkit import RDLogger
from rdkit.Chem import rdMolDescriptors 
from rdkit.Chem.SaltRemover import SaltRemover
from tqdm import tqdm
import os
import time

# Silence RDKit warnings
RDLogger.DisableLog('rdApp.*') 

class ElectrolyteCleaner:
    def __init__(self):
        self.remover = SaltRemover()
        self.name_cache = {}
        # Request headers to reduce the chance of being blocked
        self.headers = {'User-Agent': 'Mozilla/5.0 (Scientific Research Data Cleaning)'}
        
    def _clean_text_name(self, name):
        """Lightweight name cleaning to fix common LLM typos."""
        n = name.strip()
        # Fix common fluorine spelling mistakes
        n = n.replace("flouro", "fluoro").replace("Flouro", "Fluoro")
        return n

    def query_opsin(self, name):
        """Use the OPSIN API to parse IUPAC names (works well for phosphates)."""
        try:
            url = f"https://opsin.ch.cam.ac.uk/opsin/{name}.json"
            response = requests.get(url, headers=self.headers, timeout=5)
            if response.status_code == 200:
                data = response.json()
                return data.get("smiles")
        except:
            pass
        return None

    def query_cir(self, name):
        """Use the NCI/CADD Resolver (Cactus)."""
        try:
            # Basic URL encoding for special characters
            url = f"https://cactus.nci.nih.gov/chemical/structure/{name}/smiles"
            response = requests.get(url, headers=self.headers, timeout=5)
            if response.status_code == 200:
                return response.text.strip()
        except:
            pass
        return None

    def query_pubchem(self, name):
        """Fallback PubChem query."""
        try:
            compounds = pcp.get_compounds(name, 'name')
            if compounds:
                return compounds[0].smiles
        except:
            pass
        return None

    def resolve_name_to_smiles(self, raw_name):
        clean_name = self._clean_text_name(raw_name)
        if not clean_name: return None, "Empty Name"
        
        # 0. Check the local cache
        if clean_name in self.name_cache:
            return self.name_cache[clean_name], "Cache"

        # --- Multi-source cascading lookup ---
        
        # 1. OPSIN (fastest and most accurate for IUPAC)
        smiles = self.query_opsin(clean_name)
        if smiles:
            self.name_cache[clean_name] = smiles
            return smiles, "OPSIN"
            
        # 2. PubChem (widest coverage)
        smiles = self.query_pubchem(clean_name)
        if smiles:
            self.name_cache[clean_name] = smiles
            return smiles, "PubChem"

        # 3. CIR (supplemental source)
        smiles = self.query_cir(clean_name)
        if smiles:
            self.name_cache[clean_name] = smiles
            return smiles, "CIR_NCI"
        
        # 4. Fallback if all lookups fail
        self.name_cache[clean_name] = None
        return None, "Lookup Failed"

    def standardize_molecule(self, smiles, name):
        mol = None
        source = "LLM_Raw"
        lookup_source = None
        
        # A. Prefer multi-source name resolution
        resolved_smiles, method = self.resolve_name_to_smiles(name)
        if resolved_smiles:
            try:
                mol = Chem.MolFromSmiles(resolved_smiles)
                source = method # Track which upstream lookup succeeded
            except:
                pass
        
        # B. Fall back to the original SMILES if names cannot be resolved
        if mol is None and smiles:
            try:
                mol = Chem.MolFromSmiles(smiles)
                source = "LLM_Raw"
            except:
                pass

        if mol is None:
            return None, None, None, "Invalid Structure"

        # C. Strip salts and normalize
        try:
            stripped_mol = self.remover.StripMol(mol)
            frags = Chem.GetMolFrags(stripped_mol, asMols=True)
            if len(frags) > 1:
                mol = max(frags, default=mol, key=lambda m: m.GetNumAtoms())
            else:
                mol = stripped_mol
                
            canonical_smiles = Chem.MolToSmiles(mol, isomericSmiles=True, canonical=True)
            return mol, canonical_smiles, source, None
        except:
            return None, None, None, "Normalization Failed"

    def is_target_molecule(self, mol):
        if mol is None: return False, "Null"
        try:
            atoms = [atom.GetSymbol() for atom in mol.GetAtoms()]
            if 'F' not in atoms: return False, "No Fluorine"
            metals = {'Li', 'Na', 'K', 'Mg', 'Ca', 'Al', 'Zn', 'Cu', 'Fe', 'Ni', 'Co', 'Mn'}
            if set(atoms).intersection(metals): return False, "Has Metal"
            if 'C' not in atoms: return False, "No Carbon"
            # Phosphates usually contain P; optional sanity check
        except:
            return False, "Check Error"
        return True, "Valid"

def process_files(file_list, jsonl_out, csv_out, failed_file):
    processor = ElectrolyteCleaner()
    unique_molecules = {}
    failed_records = [] 
    raw_data = []
    
    print("Loading files...")
    for f_path in file_list:
        if os.path.exists(f_path):
            with open(f_path, 'r', encoding='utf-8') as f:
                for line in f:
                    try: raw_data.append(json.loads(line))
                    except: continue
    
    print(f"Loaded {len(raw_data)} records; running combined [OPSIN + PubChem + CIR] validation...")
    
    for entry in tqdm(raw_data):
        full_name = entry.get('molecule_name_full', '')
        raw_smiles = entry.get('smiles')
        
        if not full_name or len(full_name) > 200: continue

        mol, can_smiles, source, error = processor.standardize_molecule(raw_smiles, full_name)
        
        if mol is None:
            failed_records.append({"name": full_name, "raw_smiles": raw_smiles, "reason": error})
            continue
        
        is_target, reject_reason = processor.is_target_molecule(mol)
        if is_target:
            if can_smiles not in unique_molecules:
                unique_molecules[can_smiles] = {
                    "molecule_name": full_name,
                    "smiles": can_smiles,
                    "formula": rdMolDescriptors.CalcMolFormula(mol),
                    "source_method": source,
                    "papers": set(), "roles": set()
                }
            unique_molecules[can_smiles]['papers'].add(entry.get('paper_doi'))
            unique_molecules[can_smiles]['roles'].add(entry.get('role'))
        else:
            failed_records.append({
                "name": full_name, "raw_smiles": raw_smiles, 
                "standardized": can_smiles, "reason": reject_reason
            })

    # --- Export phase ---
    output_data = []
    for smiles, data in unique_molecules.items():
        output_data.append({
            "molecule_name": data["molecule_name"],
            "smiles": smiles,
            "formula": data["formula"],
            "doi_count": len(data["papers"]),
            "dois": list(data["papers"]),  # Convert sets to lists for JSON serialization
            "roles": list(data["roles"]),
            "verified_by": data["source_method"]
        })
    
    # 1. Save CSV output
    print(f"Saving CSV to: {csv_out}")
    df = pd.DataFrame(output_data)
    # Convert list columns to delimited strings so Excel renders them correctly
    df['dois'] = df['dois'].apply(lambda x: '; '.join(x))
    df['roles'] = df['roles'].apply(lambda x: '; '.join(x))
    df.to_csv(csv_out, index=False, encoding='utf-8-sig') # utf-8-sig keeps Excel from garbling UTF-8

    # 2. Save JSONL output
    print(f"Saving JSONL to: {jsonl_out}")
    with open(jsonl_out, 'w', encoding='utf-8') as f:
        for item in output_data: 
            f.write(json.dumps(item) + '\n')

    # 3. Save failure log
    if failed_records:
        pd.DataFrame(failed_records).to_csv(failed_file, index=False, encoding='utf-8-sig')
        print(f"Wrote failure log: {failed_file}")

    print(f"Processing complete. Final valid molecules: {len(unique_molecules)}")

# --- Final configuration ---
input_files = [
    'literature_testset_molecules_full_V1.jsonl', 
    'literature_testset_molecules_full_V2.jsonl'
]

# Define the output filenames explicitly here
output_jsonl = 'fluorinated_electrolytes_final.jsonl'
output_csv   = 'fluorinated_electrolytes_final_with_stats.csv'  # Explicit CSV output
failed_log   = 'failed_molecules_log.csv'

if __name__ == "__main__":
    process_files(input_files, output_jsonl, output_csv, failed_log)