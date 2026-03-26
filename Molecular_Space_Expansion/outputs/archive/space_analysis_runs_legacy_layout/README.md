# Space Analysis Runs

Each subfolder is one saved analysis run or ablation.

Run directories:

- `legacy_precomputed_local_mpnn/`
  - Early baseline run.
  - `ChemBERTa` came from precomputed `.npy` embeddings.
  - `gnn` came from the deterministic local fallback `local_mpnn`, not a pretrained GNN.
- `chemberta_pooling_mean_ablation/`
  - ChemBERTa pooling ablation using mean pooling.
  - Used to verify that the poor old ChemBERTa result was largely an implementation choice.
- `chemberta_pooling_cls_ablation/`
  - Same ablation, but with CLS pooling.
  - This is the improved ChemBERTa setting.
- `pretrained_mhg_ged_main/`
  - Main four-space run using `ChemBERTa(cls)`, `SMILES Transformer`, and pretrained graph backend `MHG-GED`.
- `pretrained_grover_main/`
  - Main four-space run using `ChemBERTa(cls)`, `SMILES Transformer`, and pretrained graph backend `GROVER`.

Common file meanings inside a run directory:

- `analysis_dataset.csv`
  - Standardized molecule table used for the run.
- `dataset_summary.json`
  - Dataset-level counts and preprocessing summary.
- `method_summary.json`
  - Which methods were run, feature dimensions, cluster counts, noise counts, and notes.
- `cross_space_summary.json` / `cross_space_summary.csv`
  - Cross-method neighbor overlap and cluster agreement.
- `cross_space_neighbors.csv`
  - Per-molecule neighbor overlap between spaces.
- `expansion_region_suggestions.csv`
  - Heuristic conservative / bridge / exploratory suggestions.
- `expansion_region_summary.json`
  - Region counts.
- `analysis_report.md`
  - Short textual summary of the run.
- `quality_assessment/`
  - Method-level and cluster-level quality metrics that do not use ECFP as ground truth.

Common file meanings inside each method subfolder:

- `*_features.npy`
  - Feature matrix or embedding matrix for that method.
- `*_similarity.npy`
  - Pairwise similarity matrix for that method.
- `*_projection.csv`
  - 2D coordinates, cluster labels, and density scores per molecule.
- `*_projection.png`
  - 2D projection plot.
- `*_cluster_summary.csv`
  - Cluster size and dominant metadata summary.
- `*_representatives.csv`
  - Representative molecules chosen per cluster.
- `*_neighbors.csv`
  - Top nearest neighbors per molecule.
