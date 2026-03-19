# script/mol_parser.py
import subprocess
import shutil
from pathlib import Path
from rdkit import Chem
from rdkit.Chem import AllChem, Descriptors
from config import logger

class MoleculeParser:
    @staticmethod
    def prepare_pdb(filepath: Path, mol_name: str, out_dir: Path):
        """
        Converts input files to PDB format.
        Uses OpenBabel for XYZ/MOL/MOL2 to correctly infer bonds (CONECT) for ACPYPE.
        Returns: (pdb_path, molecular_weight)
        """
        ext = filepath.suffix.lower()
        pdb_path = out_dir / f"{mol_name}.pdb"
        mw = 0.0

        try:
            if ext == '.smi':
                with open(filepath, 'r') as f:
                    smiles = f.readline().strip().split()[0]
                mol = Chem.MolFromSmiles(smiles)
                if mol:
                    mol = Chem.AddHs(mol)
                    AllChem.EmbedMolecule(mol, randomSeed=42)
                    AllChem.MMFFOptimizeMolecule(mol)
                    Chem.MolToPDBFile(mol, str(pdb_path))
                    mw = Descriptors.MolWt(mol)
                    
            elif ext in ['.xyz', '.mol', '.mol2', '.pdb']:
                if ext == '.pdb':
                    shutil.copy(filepath, pdb_path)
                else:
                    # Use OpenBabel to infer bonds and output a clean PDB.
                    # stderr is routed to DEVNULL to hide '1 molecule converted' spam.
                    cmd = ["obabel", f"-i{ext[1:]}", str(filepath), "-opdb", "-O", str(pdb_path)]
                    subprocess.run(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
                
                # Calculate Molecular Weight via RDKit from the robust PDB
                mol = Chem.MolFromPDBFile(str(pdb_path), removeHs=False)
                if mol:
                    mw = Descriptors.MolWt(mol)
                else:
                    mw = MoleculeParser._fallback_mw(pdb_path)
            else:
                logger.error(f"[{mol_name}] Unsupported format: {ext}")
                return None, 0.0

        except Exception as e:
            logger.error(f"[{mol_name}] Structure parsing failed: {e}")
            return None, 0.0

        if mw <= 1.0:
            logger.error(f"[{mol_name}] Invalid molecular weight.")
            return None, 0.0

        return pdb_path, mw

    @staticmethod
    def _fallback_mw(pdb_path: Path):
        """Calculates MW directly from text if RDKit fails to parse."""
        mw = 0.0
        pt = Chem.GetPeriodicTable()
        try:
            with open(pdb_path, 'r') as f:
                for line in f:
                    if line.startswith("HETATM") or line.startswith("ATOM"):
                        element = line[76:78].strip()
                        if not element: element = line[12:16].strip()[0]
                        element_clean = ''.join([i for i in element if i.isalpha()]).capitalize()
                        try:
                            mw += pt.GetAtomicWeight(pt.GetAtomicNumber(element_clean))
                        except Exception:
                            pass
        except Exception:
            pass
        return max(mw, 50.0)