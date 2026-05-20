# Molecular Space Definition

This module defines and analyzes the fluorinated electrolyte molecular space. Molecule-generation code has been moved to `Molecular_Space_Generation/`.

## Role

- Build a curated analysis set from the literature-derived seed pool.
- Compare multiple molecular representations on the same dataset.
- Identify chemically meaningful clusters and neighborhood structure.
- Publish curated outputs for downstream space-guided generation.

## Main Conclusions

- `SMILES Transformer` is the strongest fine-grained chemistry map.
- `GROVER` is the strongest graph-based corroboration.
- `ECFP / Morgan` is the conservative structural baseline.

These three views are the maintained basis for downstream generation.

## Layout

```text
Molecular_Space_Definition/
|-- scripts/
|   |-- analysis/      # Space-analysis workflows
|   `-- common/        # Shared chemistry utilities
|-- outputs/           # Curated reports and published analysis artifacts
|-- models/            # Local model assets, ignored except README
|-- third_party/       # Downloaded upstream source snapshots, ignored except README
|-- run_space_analysis.py
`-- README.md
```

## Quick Start

Download model assets if needed:

```bash
python Molecular_Space_Definition/scripts/analysis/download_model_assets.py --assets all
```

Run the space analysis:

```bash
python Molecular_Space_Definition/run_space_analysis.py \
  --methods ecfp smiles_lm smiles_transformer gnn \
  --smiles-model Molecular_Space_Definition/models/chemberta/DeepChem_ChemBERTa-77M-MTR \
  --offline-models \
  --smiles-pooling cls \
  --graph-model grover_base \
  --use-umap \
  --use-hdbscan \
  --log-level INFO
```

Rebuild the curated output layout:

```bash
python Molecular_Space_Definition/scripts/analysis/publish_space_analysis_outputs.py --force
```

## Key Outputs

- `outputs/space_analysis/current_822_light/`: lightweight 822-molecule seed-space review package.
- `outputs/space_analysis/current_822/`: full local 822-molecule seed-space analysis with runtime matrices.
- `outputs/space_analysis/stage_10_expanded_24327/`: final 24,327-molecule staged-expansion space.
- `outputs/space_analysis/stage_*_expanded_*/`: canonical cumulative stage spaces used for true stage-wise cluster growth.

## Environment

- Original tested environment: Python `3.10`.
- Install `rdkit` with Conda, then install `requirements.txt`.
- Model files under `models/` are local assets and are intentionally not committed.
- Large `.npy` feature and similarity matrices are local reproducibility assets and are ignored by Git. Keep CSV, JSON, Markdown, and figure summaries for review and manuscript use.
