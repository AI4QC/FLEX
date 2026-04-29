# Data Folder

This folder stores the data artifacts for `smiles_transformer_pretrained`.

Common file meanings:

- `analysis_dataset.csv`
  - Standardized molecule table.
- `dataset_summary.json`
  - Dataset-level preprocessing summary.
- `method_context.json`
  - Run source, method summary, and method-level quality summary.
- `cluster_quality_summary.csv`
  - Cluster-level quality metrics for this representation.
- `*_cluster_assignment_summary.csv`
  - Cluster sizes plus core / border / noise assignment counts.
- `*_features.npy`
  - NumPy binary array file storing the representation matrix.
- `*_similarity.npy`
  - NumPy binary array file storing the pairwise similarity matrix.
- `*_projection.csv`
  - 2D coordinates, final cluster labels, assignment stage, confidence, and local density scores.
- `*_cluster_summary.csv`
  - Cluster sizes and dominant family/role metadata.
- `*_neighbors.csv`
  - Nearest-neighbor table.
- `*_representatives.csv`
  - Representative molecules near each cluster center.
