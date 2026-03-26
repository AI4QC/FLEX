# Data Folder

This folder stores all non-Markdown data artifacts for this curated run.

Top-level files:

- `analysis_dataset.csv`
  - Standardized molecule table used for the run.
- `dataset_summary.json`
  - Dataset-level counts and preprocessing summary.
- `method_summary.json`
  - Which representations were run, feature dimensions, cluster counts, and notes.
- `cross_space_summary.csv` / `cross_space_summary.json`
  - Cross-representation neighbor overlap and cluster agreement summary.
- `cross_space_neighbors.csv`
  - Molecule-level neighbor overlap across representations.
- `expansion_region_suggestions.csv`
  - Conservative / bridge / exploratory region suggestions.
- `expansion_region_summary.json`
  - Region counts.

Subfolders:

- `quality_assessment/`
  - Method-level and cluster-level quality metrics.
- `ecfp/`
  - Structural fingerprint artifacts.
- `smiles_lm_chemberta_cls/`
  - `ChemBERTa(cls)` artifacts.
- `smiles_transformer_pretrained/`
  - SMILES Transformer artifacts.
- `gnn_mhg_ged/`
  - Graph representation artifacts for this run.
