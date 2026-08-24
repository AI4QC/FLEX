# Analysis Code

This folder contains the maintained molecular-space analysis code.

Main files:

- `space_analysis.py`
  - Core multi-representation space analysis pipeline.
  - Supports `ecfp`, `ChemBERTa`, `SMILES Transformer`, `MHG-GED`, and `GROVER`.
- `download_model_assets.py`
  - Downloads and stores model assets under `Molecular_Space_Definition/models/` and `third_party/`.
- `assess_space_analysis.py`
  - Post hoc quality assessment that does not treat ECFP as ground truth.
  - Computes coverage, silhouette, family purity, role alignment, cluster separation, cluster-balance, and granularity metrics.
  - Produces the final `heuristic_overall_score` table used in the curated outputs.
- `publish_space_analysis_outputs.py`
  - Reorganizes raw run outputs into the curated `selected_best_methods / ECFP / Smiles_LLM / GNN / archive` layout.
- `redraw_published_projection_figures.py`
  - Regenerates projection figures for an already-published output directory.
