from __future__ import annotations

import json
from pathlib import Path
from typing import Iterable

from rdkit import Chem
from rdkit.Chem import AllChem
import pandas as pd


BLACKLIST_SMARTS = [
    "[Cl][C](=O)",  # acyl chloride
    "OO",  # peroxide-like
    "[N-]=[N+]=N",  # azide-like
]


def load_jsonl(paths: Iterable[Path]):
    for p in paths:
        with Path(p).open("r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                yield json.loads(line)


def pass_blacklist(mol: Chem.Mol) -> bool:
    for sm in BLACKLIST_SMARTS:
        try:
            patt = Chem.MolFromSmarts(sm)
        except Exception:
            patt = None
        if patt and mol.HasSubstructMatch(patt):
            return False
    return True


def main():
    raw_files = [
        Path("data/raw/candidates_llm.jsonl"),
    ]
    rows = []
    seen = set()
    for rec in load_jsonl(raw_files):
        smiles = rec.get("smiles", "")
        mol = Chem.MolFromSmiles(smiles)
        if mol is None:
            rows.append({"smiles": smiles, "valid": False, "reason": "parse_fail", **rec})
            continue
        if not pass_blacklist(mol):
            rows.append({"smiles": smiles, "valid": False, "reason": "blacklist", **rec})
            continue
        can = Chem.MolToSmiles(mol, canonical=True)
        if can in seen:
            rows.append({"smiles": can, "valid": False, "reason": "duplicate", **rec})
            continue
        seen.add(can)
        inchikey = Chem.inchi.MolToInchiKey(mol)
        rows.append({"smiles": can, "inchikey": inchikey, "valid": True, "reason": "ok", **rec})

    df = pd.DataFrame(rows)
    out = Path("data/clean/validated.parquet")
    out.parent.mkdir(parents=True, exist_ok=True)
    if not df.empty:
        if "valid" not in df.columns:
            df["valid"] = False
        df.to_parquet(out, index=False)
        kept = int(df[df.valid].shape[0]) if "valid" in df.columns else 0
        print(f"validated {len(df)} items, kept {kept} -> {out}")
    else:
        df = pd.DataFrame(columns=["name","family","smiles","valid","reason"])
        df.to_parquet(out, index=False)
        print("validated 0 items, wrote empty parquet ->", out)

    sdf = Path("data/clean/valid_3d.sdf")
    writer = Chem.SDWriter(str(sdf))
    kept3d = 0
    if not df.empty and "valid" in df.columns:
        for smi in df.loc[df.valid, "smiles"].tolist():
            mol = Chem.MolFromSmiles(smi)
            mol = Chem.AddHs(mol)
            try:
                AllChem.EmbedMolecule(mol, AllChem.ETKDG())
                AllChem.UFFOptimizeMolecule(mol, maxIters=200)
                Chem.SanitizeMol(mol)
                writer.write(mol)
                kept3d += 1
            except Exception:
                continue
    writer.close()
    print(f"wrote {kept3d} 3D structures to {sdf}")


if __name__ == "__main__":
    main()

