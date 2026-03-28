# Space Quality Report

## Method Ranking
- smiles_transformer: score=0.774, coverage=0.876, core=0.876, border=0.000, silhouette=0.12904903292655945, family_purity=0.534, cluster_gap=0.019, largest_cluster_fraction=0.169
- gnn: score=0.633, coverage=0.900, core=0.900, border=0.000, silhouette=0.19835814833641052, family_purity=0.480, cluster_gap=0.014, largest_cluster_fraction=0.230
- smiles_lm: score=0.565, coverage=1.000, core=1.000, border=0.000, silhouette=0.12730753421783447, family_purity=0.466, cluster_gap=0.174, largest_cluster_fraction=0.685
- ecfp: score=0.348, coverage=0.994, core=0.994, border=0.000, silhouette=0.058364417242626074, family_purity=0.438, cluster_gap=0.084, largest_cluster_fraction=0.734

## Per-Axis Leaders
- Highest heuristic overall score: smiles_transformer (used only as a compact summary heuristic, not as a single source of truth).
- Best coverage / lowest noise: smiles_lm (clustered_fraction=1.000).
- Strongest geometric separation: gnn (silhouette=0.19835814833641052).
- Highest family purity among clustered points: smiles_transformer (weighted_family_purity=0.534).
- Largest within-vs-between similarity gap: smiles_lm (cluster_gap=0.174).
- Most balanced cluster-size profile: smiles_transformer (largest_cluster_fraction=0.169).
- Most exploratory / fragmented method: smiles_transformer (noise_fraction=0.124).
