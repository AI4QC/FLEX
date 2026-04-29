# Data Folder

This folder stores the data artifacts for the selected best methods only.

Top-level files:

- `analysis_dataset.csv`
  - Standardized molecule table.
- `dataset_summary.json`
  - Dataset-level preprocessing summary.
- `method_summary.json`
  - Method summary restricted to the three selected best methods.
- `quality_assessment/`
  - Quality summary restricted to the three selected best methods.
  - Includes the cross-method score table and score explanation.

Subfolders:

- `ecfp/`
  - Selected fingerprint baseline artifacts.
- `smiles_transformer_pretrained/`
  - Selected sequence-model artifacts.
- `gnn_grover/`
  - Selected graph-model artifacts.
