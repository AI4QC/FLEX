#!/usr/bin/env python3
"""Render deterministic SVG structures for P4 candidates new to all P0-P3 Top20 sets."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path

from rdkit import Chem, rdBase
from rdkit.Chem import rdDepictor
from rdkit.Chem.Draw import rdMolDraw2D


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--summary-json", type=Path, required=True)
    parser.add_argument("--candidate-cards", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    summary = json.loads(args.summary_json.read_text(encoding="utf-8"))
    candidate_ids = summary["p4_new_vs_all_prior_top20"]
    with args.candidate_cards.open("r", encoding="utf-8-sig", newline="") as handle:
        metadata = {row["candidate_id"]: row for row in csv.DictReader(handle)}
    missing = sorted(set(candidate_ids) - set(metadata))
    if missing:
        raise ValueError(f"missing candidate metadata: {missing}")

    args.output_dir.mkdir(parents=True, exist_ok=True)
    records = []
    for candidate_id in candidate_ids:
        row = metadata[candidate_id]
        smiles = row["smiles_canonical"]
        molecule = Chem.MolFromSmiles(smiles)
        if molecule is None:
            raise ValueError(f"invalid SMILES for {candidate_id}: {smiles}")
        rdDepictor.Compute2DCoords(molecule)
        drawer = rdMolDraw2D.MolDraw2DSVG(420, 260)
        options = drawer.drawOptions()
        options.bondLineWidth = 2.0
        options.minFontSize = 14
        options.padding = 0.08
        drawer.DrawMolecule(molecule, legend=f"{candidate_id}   {row['formula']}")
        drawer.FinishDrawing()
        output = args.output_dir / f"{candidate_id}.svg"
        output.write_text(drawer.GetDrawingText(), encoding="utf-8")
        png_drawer = rdMolDraw2D.MolDraw2DCairo(420, 260)
        png_options = png_drawer.drawOptions()
        png_options.bondLineWidth = 2.0
        png_options.minFontSize = 14
        png_options.padding = 0.08
        png_drawer.DrawMolecule(molecule, legend=f"{candidate_id}   {row['formula']}")
        png_drawer.FinishDrawing()
        png_output = args.output_dir / f"{candidate_id}.png"
        png_output.write_bytes(png_drawer.GetDrawingText())
        records.append(
            {
                "candidate_id": candidate_id,
                "smiles": smiles,
                "formula": row["formula"],
                "svg": output.name,
                "sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
                "png": png_output.name,
                "png_sha256": hashlib.sha256(png_output.read_bytes()).hexdigest(),
            }
        )

    manifest = {
        "renderer": f"RDKit {rdBase.rdkitVersion}",
        "source_summary": str(args.summary_json),
        "source_candidate_cards": str(args.candidate_cards),
        "count": len(records),
        "structures": records,
    }
    (args.output_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
