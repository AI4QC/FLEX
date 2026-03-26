# Space Quality Report

## Method Ranking
- smiles_transformer: score=0.575, coverage=0.546, silhouette=0.2490690052509308, family_purity=0.693, cluster_gap=0.035
- smiles_lm: score=0.471, coverage=0.732, silhouette=0.28555187582969666, family_purity=0.420, cluster_gap=0.264
- gnn: score=0.425, coverage=0.947, silhouette=0.5984521508216858, family_purity=0.402, cluster_gap=0.076
- ecfp: score=0.333, coverage=0.759, silhouette=0.07559598487158105, family_purity=0.440, cluster_gap=0.134

## Per-Axis Leaders
- Highest heuristic overall score: smiles_transformer (used only as a summary heuristic, not as a single source of truth).
- Best coverage / lowest noise: gnn (clustered_fraction=0.947).
- Strongest geometric separation: gnn (silhouette=0.5984521508216858).
- Highest family purity among clustered points: smiles_transformer (weighted_family_purity=0.693).
- Largest within-vs-between similarity gap: smiles_lm (cluster_gap=0.264).
- Most exploratory / fragmented method: smiles_transformer (noise_fraction=0.454).
