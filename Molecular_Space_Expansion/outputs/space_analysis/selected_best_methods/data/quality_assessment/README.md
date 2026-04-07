# Quality Assessment

This folder stores quantitative summaries of clustering quality.

Main files:

- `method_quality_summary.csv`
  - Method-level score table.
- `method_quality_summary.json`
  - Same information in JSON form.
- `cluster_quality_summary.csv`
  - Cluster-level purity, size, and summary statistics.

How to read the two scores:

- `candidate_score`
  - Written inside the `notes` field.
  - Used during clustering to choose the best HDBSCAN parameter setting for one method.
  - It balances:
    coverage, silhouette, cluster-separation gap, cluster-size balance, and preferred cluster-count range.
- `heuristic_overall_score`
  - Final cross-method comparison score.
  - It averages normalized method-level metrics:
    coverage, purity, label alignment, separation, silhouette, balance, and granularity.

Important note:

- These scores are summary heuristics, not absolute scientific truth.
- They are used to support interpretation, not replace chemical reading of the clusters.
