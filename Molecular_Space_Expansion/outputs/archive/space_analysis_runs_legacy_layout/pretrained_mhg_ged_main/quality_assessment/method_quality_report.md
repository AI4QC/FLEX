# Space Quality Report

## Method Ranking
- smiles_transformer: score=0.595, coverage=0.546, silhouette=0.2490690052509308, family_purity=0.693, cluster_gap=0.035
- gnn: score=0.537, coverage=0.668, silhouette=0.48071756958961487, family_purity=0.383, cluster_gap=0.399
- smiles_lm: score=0.399, coverage=0.732, silhouette=0.28555187582969666, family_purity=0.420, cluster_gap=0.264
- ecfp: score=0.287, coverage=0.759, silhouette=0.07559598487158105, family_purity=0.440, cluster_gap=0.134

## Per-Axis Leaders
- Highest heuristic overall score: smiles_transformer (used only as a summary heuristic, not as a single source of truth).
- Best coverage / lowest noise: ecfp (clustered_fraction=0.759).
- Strongest geometric separation: gnn (silhouette=0.48071756958961487).
- Highest family purity among clustered points: smiles_transformer (weighted_family_purity=0.693).
- Largest within-vs-between similarity gap: gnn (cluster_gap=0.399).
- Most exploratory / fragmented method: smiles_transformer (noise_fraction=0.454).
