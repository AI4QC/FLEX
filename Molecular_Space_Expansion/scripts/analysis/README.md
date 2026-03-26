# Analysis Code

This folder contains the maintained molecular-space analysis code.

Main files:

- `space_analysis.py`
  - Core multi-representation space analysis pipeline.
  - Supports `ecfp`, `ChemBERTa`, `SMILES Transformer`, `MHG-GED`, and `GROVER`.
- `download_model_assets.py`
  - Downloads and stores model assets under `Molecular_Space_Expansion/models/` and `third_party/`.
- `assess_space_analysis.py`
  - Post hoc quality assessment that does not treat ECFP as ground truth.
  - Computes coverage, silhouette, family purity, role alignment, and cluster separation metrics.
- `publish_space_analysis_outputs.py`
  - Reorganizes raw run outputs into the curated `main_result / ECFP / Smiles_LLM / GNN / archive` layout.
