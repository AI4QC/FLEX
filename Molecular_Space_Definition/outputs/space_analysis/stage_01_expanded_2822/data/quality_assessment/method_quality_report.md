# Space Quality Report

## Method Ranking
- gnn: score=0.712, coverage=0.936, core=0.936, border=0.000, silhouette=0.2882996201515198, family_purity=0.878, cluster_gap=0.012, largest_cluster_fraction=0.016
- ecfp: score=0.375, coverage=0.974, core=0.974, border=0.000, silhouette=0.05038815286333469, family_purity=0.612, cluster_gap=0.082, largest_cluster_fraction=0.233

## Per-Axis Leaders
- Highest heuristic overall score: gnn (used only as a compact summary heuristic, not as a single source of truth).
- Best coverage / lowest noise: ecfp (clustered_fraction=0.974).
- Strongest geometric separation: gnn (silhouette=0.2882996201515198).
- Highest family purity among clustered points: gnn (weighted_family_purity=0.878).
- Largest within-vs-between similarity gap: ecfp (cluster_gap=0.082).
- Most balanced cluster-size profile: gnn (largest_cluster_fraction=0.016).
- Most exploratory / fragmented method: gnn (noise_fraction=0.064).
