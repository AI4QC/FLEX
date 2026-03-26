# Space Analysis Outputs

This folder is the curated, advisor-facing view of the molecular-space analysis results.

Recommended reading order:

1. `main_result/`
   - Final selected four-representation result.
   - Contains `ECFP`, `ChemBERTa(cls)`, `SMILES Transformer`, and `GNN`.
   - Inside `data/`, the graph branch is named `gnn_mhg_ged` to show that the graph backend is `MHG-GED`.
2. `comparison_graph/`
   - Alternate four-representation result with the same `ECFP` and SMILES branches.
   - Inside `data/`, the graph branch is named `gnn_grover` to show that the graph backend is `GROVER`.
3. `ECFP/`, `Smiles_LLM/`, `GNN/`
   - Method-organized views for reading one representation family at a time.

Why many earlier versions existed:

- `ECFP` changes very little across runs because it is deterministic once the molecule list and Morgan settings stay fixed.
- `chemberta_pooling_mean_ablation/` and `chemberta_pooling_cls_ablation/` were targeted pooling ablations for `ChemBERTa`, not full graph-backend comparison runs.
- `legacy_precomputed_local_mpnn/` kept the earlier fallback graph path before pretrained graph models were connected.

Representation mapping:

- `ECFP/morgan_radius2_2048bits/`
  - Morgan fingerprint baseline.
- `Smiles_LLM/chemberta_cls_pooling/`
  - `ChemBERTa` with `CLS` pooling.
- `Smiles_LLM/chemberta_mean_pooling_ablation/`
  - `ChemBERTa` mean-pooling ablation.
- `Smiles_LLM/smiles_transformer_pretrained/`
  - Pretrained SMILES Transformer control.
- `GNN/local_message_passing_legacy/`
  - Local deterministic fallback graph features.
- `GNN/pretrained_mhg_ged_graph/`
  - Pretrained `MHG-GED` graph embedding.
- `GNN/pretrained_grover_graph/`
  - Pretrained `GROVER` graph embedding.

Folder structure inside each curated result:

- `README.md`
  - Human-readable summary of what the folder means.
- `figures/`
  - Projection PNG files and figure explanations.
- `data/`
  - CSV, JSON, and NPY data artifacts.
  - `*.npy` means a NumPy binary array file, typically an embedding matrix or similarity matrix.
